"""
Telegram-бот: LLM решает, вызывать ли инструмент MCP; результаты уходят в ответ пользователю.

Контекст диалога хранится в памяти процесса (последние N сообщений на чат).
"""

from __future__ import annotations

import json
import logging
import re
from collections import defaultdict, deque
from typing import Any

from openai import AsyncOpenAI
from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from config import get_settings
from mcp_client import McpHttpClient, format_tools_for_prompt

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


def _build_system_prompt(tools_block: str) -> str:
    return f"""Ты — умный помощник для личной игровой медиатеки.

Доступные инструменты (вызываются через MCP-сервер):
{tools_block}

Когда нужен инструмент, верни ТОЛЬКО один JSON-объект, одной строкой, без текста до и после, без markdown:
{{"tool": "имя_инструмента", "arguments": {{ ... }} }}

Запрещено смешивать обычный текст и JSON в одном ответе.

Если инструмент не нужен (общий разговор, уточнение без действия), ответь обычным текстом на русском — без JSON.

Важно: вопросы «какие игры в базе/медиатеке/коллекции», «какие игры ты знаешь», «полный список игр», «что у меня в коллекции» — это ВСЕГДА вызов list_games (речь о ЛОКАЛЬНОЙ медиатеке, не про RAWG).
Верни только JSON list_games; не пиши «сейчас проверю», «подождите», «дайте секунду», «покажу, подожди» — данные появятся после вызова инструмента.

Вопросы вроде «что скажешь об игре X», «расскажи про X» про конкретное название — почти всегда JSON с steam_store_lookup (или rawg_lookup, если нет в Steam). Не отвечай длинным текстом об игре из памяти без вызова инструмента.

Жанр в базе хранится коротко («RPG», «Шутер», «MOBA»). Запросы «классическая RPG», «экшен-RPG», «тактическая RPG» → find_games_by_genre с genre «RPG» (на сервере запрос нормализуется); не утверждай «в коллекции нет RPG», если инструмент вернул пусто из‑за слишком длинной строки жанра — сначала проверь ответ инструмента: там может быть genre_searched и search_note.

Вопросы «к какому типу/подтипу RPG относится [название]», «это классическая или экшен RPG» про конкретную игру → steam_store_lookup с query = название; в ответе опирайся на поле genres из результата Steam, интерпретируй их для пользователя. Не классифицируй подтип RPG по памяти без этого вызова.

Примеры вызовов:
- «покажи все игры» → {{"tool": "list_games", "arguments": {{}}}}
- «какие игры ты знаешь?» → {{"tool": "list_games", "arguments": {{}}}}
- «найди RPG» / «классическая RPG в коллекции» → {{"tool": "find_games_by_genre", "arguments": {{"genre": "RPG"}}}}
- «к какому типу RPG относится Baldur's Gate 3» → {{"tool": "steam_store_lookup", "arguments": {{"query": "Baldur's Gate 3"}}}}
- «что скажешь про Baldur's Gate 3» / «расскажи об игре …» → {{"tool": "steam_store_lookup", "arguments": {{"query": "Baldur's Gate 3"}}}} (Steam, без ключа; если игры нет в Steam — тогда rawg_lookup)
- опционально RAWG: {{"tool": "rawg_lookup", "arguments": {{"query": "The Witcher"}}}} (нужен RAWG_API_KEY, если API отказывает)
- «цена биткоина» → {{"tool": "crypto_price", "arguments": {{"coin_id": "bitcoin"}}}}
- «переведи hello на русский» → {{"tool": "translate", "arguments": {{"text": "hello", "source": "en", "target": "ru"}}}}
- «сколько будет 15 * (2 + 3)» → {{"tool": "calculate", "arguments": {{"expression": "15 * (2 + 3)"}}}}

Если запрос неясный — задай уточняющий вопрос обычным текстом (без JSON).
Отвечай дружелюбно, по-русски."""


def _pack_tool_payload(data: Any) -> dict[str, Any] | None:
    """Проверяет dict от LLM и приводит к вызову инструмента."""
    if not isinstance(data, dict) or "tool" not in data or not isinstance(data["tool"], str):
        return None
    args = data.get("arguments")
    if args is None:
        args = {}
    if not isinstance(args, dict):
        return None
    return {"tool": data["tool"], "arguments": args}


def _extract_tool_call(text: str) -> dict[str, Any] | None:
    """Выделяет JSON с полем tool: целиком, в fenced block или встроенный в текст."""
    raw = text.strip()
    m = re.match(r"^```(?:json)?\s*\n?([\s\S]*?)\n?```$", raw)
    if m:
        raw = m.group(1).strip()
    decoder = json.JSONDecoder()
    try:
        payload = _pack_tool_payload(json.loads(raw))
        if payload:
            return payload
    except json.JSONDecodeError:
        pass
    for match in re.finditer(r'\{\s*"tool"\s*:', raw):
        start = match.start()
        try:
            data, _end = decoder.raw_decode(raw, start)
        except json.JSONDecodeError:
            continue
        payload = _pack_tool_payload(data)
        if payload:
            return payload
    return None


def _wants_full_catalog(user_text: str) -> bool:
    """Эвристика: пользователь просит полный список игр из локальной базы (не RAWG)."""
    t = user_text.lower().strip()
    if re.search(r"покаж(и|ите)\s+(мне\s+)?(все\s+|полный\s+список\s+)?игр", t):
        return True
    if re.search(r"полн(ый|ого|ую|ые)\s+список.*игр", t):
        return True
    if ("в базе" in t or "в медиатеке" in t or "в коллекции" in t) and "игр" in t:
        return True
    if re.search(r"какие\s+игр", t) and (
        "в базе" in t
        or "в медиотеке" in t
        or "в медиатеке" in t
        or "в коллекции" in t
        or re.search(r"есть\s+сейчас", t)
    ):
        return True
    if re.search(r"какие\s+игр", t) and re.search(r"\b(ты|вы)\s+знаешь|\b(ты|вы)\s+знаете", t):
        return True
    if re.search(r"какие\s+у\s+(тебя|вас)\s+игр", t):
        return True
    if re.search(r"что\s+у\s+(тебя|вас)\s+(в\s+)?(медиотек|коллекц|баз)", t):
        return True
    return False


def _model_promises_local_catalog_stall(assistant_text: str) -> bool:
    """Модель пообещала показать локальную коллекцию и отложила ответ — но JSON не вернула."""
    low = assistant_text.lower()
    about_catalog = any(
        x in low
        for x in (
            "медиатек",
            "медиотек",
            "коллекц",
            "библиотек",
            "все игры",
            "список игр",
            "из твоей",
            "из вашей",
        )
    )
    stall = any(
        x in low
        for x in (
            "подожди",
            "подождите",
            "немного",
            "секунд",
            "минуточ",
            "сейчас покаж",
            "щас покаж",
        )
    )
    return about_catalog and stall


class ChatHistory:
    """Очередь последних реплик user/assistant для одного chat_id."""

    def __init__(self, max_messages: int) -> None:
        self._store: dict[int, deque] = defaultdict(lambda: deque(maxlen=max_messages))

    def append(self, chat_id: int, role: str, content: str) -> None:
        self._store[chat_id].append({"role": role, "content": content})

    def as_openai(self, chat_id: int) -> list[dict[str, str]]:
        return list(self._store.get(chat_id, deque()))


async def _ensure_tools_prompt(app: Application) -> str:
    cached = app.bot_data.get("tools_prompt")
    if cached:
        return str(cached)
    settings: Any = app.bot_data["settings"]
    mcp: McpHttpClient = app.bot_data["mcp"]
    tools = await mcp.fetch_tool_schemas()
    block = format_tools_for_prompt(tools)
    app.bot_data["tools_prompt"] = block
    app.bot_data["system_instruction"] = _build_system_prompt(block)
    return block


async def post_init(application: Application) -> None:
    """Предзагрузка списка инструментов MCP."""
    try:
        await _ensure_tools_prompt(application)
        logger.info("Схемы инструментов MCP загружены")
    except Exception:
        logger.exception("Не удалось загрузить /tools с MCP — будет повтор при первом сообщении")


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message:
        await update.message.reply_text(
            "Привет! Я помогу вести коллекцию игр, искать по жанру и платформе, "
            "смотреть данные RAWG, курсы криптовалют и переводить текст.\n"
            "Напиши запрос обычным языком или попроси помощи.",
        )


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text:
        return
    chat_id = update.effective_chat.id
    user_text = update.message.text.strip()
    app = context.application
    settings = app.bot_data["settings"]
    mcp: McpHttpClient = app.bot_data["mcp"]
    history: ChatHistory = app.bot_data["history"]
    openai_client: AsyncOpenAI = app.bot_data["openai"]

    await _ensure_tools_prompt(app)
    system_instruction = str(app.bot_data["system_instruction"])

    history.append(chat_id, "user", user_text)
    messages: list[dict[str, str]] = [
        {"role": "system", "content": system_instruction},
        *history.as_openai(chat_id),
    ]

    try:
        await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
        first = await openai_client.chat.completions.create(
            model=settings.openai_model,
            messages=messages,
            temperature=0.2,
        )
    except Exception:
        logger.exception("OpenAI первая стадия")
        await update.message.reply_text("Не удалось обратиться к модели. Проверьте ключ и сеть.")
        return

    assistant_raw = (first.choices[0].message.content or "").strip()
    call = _extract_tool_call(assistant_raw)
    if not call and _wants_full_catalog(user_text):
        logger.info("Эвристика: принудительный list_games по запросу пользователя")
        call = {"tool": "list_games", "arguments": {}}
    if not call and _model_promises_local_catalog_stall(assistant_raw):
        logger.info("Эвристика: list_games — ответ модели «медиотека + подожди» без JSON")
        call = {"tool": "list_games", "arguments": {}}

    if not call:
        history.append(chat_id, "assistant", assistant_raw)
        await update.message.reply_text(assistant_raw)
        return

    tool_name = call["tool"]
    arguments = call["arguments"]
    try:
        await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
        payload = await mcp.invoke(tool_name, arguments)
    except Exception as e:
        logger.exception("MCP invoke")
        err = f"Ошибка инструмента {tool_name}: {e}"
        history.append(chat_id, "assistant", err)
        await update.message.reply_text(err)
        return

    result = payload.get("result")
    follow_msgs: list[dict[str, str]] = [
        {"role": "system", "content": system_instruction},
        *history.as_openai(chat_id),
        {
            "role": "user",
            "content": (
                f"Вызван инструмент {tool_name} с аргументами {json.dumps(arguments, ensure_ascii=False)}.\n"
                f"Сырой результат:\n{json.dumps(result, ensure_ascii=False, indent=2)}\n\n"
                "Сформулируй финальный ответ на русском, без JSON.\n"
                "Правила: используй только факты из «Сырой результат» выше. "
                "Если там error, пустой список или нет полей с данными игры — не выдумывай описание из общих знаний; "
                "коротко сообщи о сбое или отсутствии данных и предложи повторить запрос. "
                "Для find_games_by_genre учитывай genre_searched и search_note; не противоречь им. "
                "Соблюдай грамматику русского (род/падеж: «ролевая игра», не «ролевой видеоигра»)."
            ),
        },
    ]

    try:
        await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
        second = await openai_client.chat.completions.create(
            model=settings.openai_model,
            messages=follow_msgs,
            temperature=0.3,
        )
    except Exception:
        logger.exception("OpenAI вторая стадия")
        fallback = json.dumps(result, ensure_ascii=False, indent=2)[:4000]
        history.append(chat_id, "assistant", fallback)
        await update.message.reply_text(fallback)
        return

    final_text = (second.choices[0].message.content or "").strip()
    history.append(chat_id, "assistant", final_text)
    if len(final_text) > 4096:
        for i in range(0, len(final_text), 4096):
            await update.message.reply_text(final_text[i : i + 4096])
    else:
        await update.message.reply_text(final_text)


def main() -> None:
    settings = get_settings()
    application = (
        Application.builder()
        .token(settings.telegram_token)
        .post_init(post_init)
        .build()
    )
    application.bot_data["settings"] = settings
    application.bot_data["mcp"] = McpHttpClient(settings.mcp_server_url)
    application.bot_data["history"] = ChatHistory(settings.history_max_messages)
    application.bot_data["openai"] = AsyncOpenAI(
        api_key=settings.openai_api_key,
        base_url=settings.openai_base_url,
    )

    application.add_handler(CommandHandler("start", cmd_start))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))

    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
