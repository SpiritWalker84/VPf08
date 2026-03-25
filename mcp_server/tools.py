"""
Определения инструментов MCP (JSON Schema) и их исполнение.

Внешние API: RAWG, Steam Store, CoinGecko, LibreTranslate — открытые конечные точки.
"""

from __future__ import annotations

import ast
import operator
import os
import re
from typing import Any

import httpx

import db

# --- Безопасный калькулятор (без eval): только числа и + - * / ** скобки ---

_ALLOWED_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}
_ALLOWED_UNARY = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def _eval_ast(node: ast.expr) -> float:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _ALLOWED_UNARY:
        return float(_ALLOWED_UNARY[type(node.op)](_eval_ast(node.operand)))
    if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED_BINOPS:
        left = _eval_ast(node.left)
        right = _eval_ast(node.right)
        if type(node.op) is ast.Div and right == 0:
            raise ZeroDivisionError("Деление на ноль")
        return float(_ALLOWED_BINOPS[type(node.op)](left, right))
    if isinstance(node, ast.Expression):
        return _eval_ast(node.body)
    raise ValueError("Недопустимое выражение")


def safe_calculate(expression: str) -> dict[str, Any]:
    """Вычисляет арифметическое выражение над числами."""
    raw = expression.strip()
    if not raw:
        raise ValueError("Пустое выражение")
    if not re.fullmatch(r"[0-9+\-*/().\s]+", raw):
        raise ValueError("Разрешены только цифры, операторы + - * / ** и скобки")
    tree = ast.parse(raw, mode="eval")
    value = _eval_ast(tree)
    return {"expression": raw, "result": value}


MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "list_games",
        "description": "Возвращает полный список игр из личной медиатеки",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "find_game",
        "description": "Находит игры по частичному совпадению названия",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Фрагмент названия игры",
                }
            },
            "required": ["name"],
        },
    },
    {
        "name": "find_games_by_platform",
        "description": "Игры на указанной платформе (частичное совпадение)",
        "inputSchema": {
            "type": "object",
            "properties": {
                "platform": {
                    "type": "string",
                    "description": "Платформа, например PC или Switch",
                }
            },
            "required": ["platform"],
        },
    },
    {
        "name": "find_games_by_genre",
        "description": (
            "Игры по жанру (в БД короткие ярлыки: RPG, Шутер, MOBA…). "
            "Подтипы вроде «классическая RPG», «экшен-RPG» на сервере приводятся к RPG."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "genre": {
                    "type": "string",
                    "description": "Жанр, например RPG или Экшен",
                }
            },
            "required": ["genre"],
        },
    },
    {
        "name": "find_games_by_status",
        "description": "Игры с заданным статусом (в библиотеке, в процессе, пройдена…)",
        "inputSchema": {
            "type": "object",
            "properties": {
                "status": {
                    "type": "string",
                    "description": "Статус прохождения / учёта",
                }
            },
            "required": ["status"],
        },
    },
    {
        "name": "add_game",
        "description": "Добавить игру в коллекцию",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Название"},
                "platform": {"type": "string", "description": "Платформа"},
                "genre": {"type": "string", "description": "Жанр"},
                "status": {
                    "type": "string",
                    "description": "Статус (по умолчанию «в библиотеке»)",
                },
                "hours_played": {
                    "type": "number",
                    "description": "Накопленные часы",
                },
                "rating": {"type": "number", "description": "Оценка 0–10 (необязательно)"},
                "notes": {"type": "string", "description": "Заметки"},
            },
            "required": ["title", "platform", "genre"],
        },
    },
    {
        "name": "calculate",
        "description": "Безопасный калькулятор: + − × ÷ и **, скобки, вещественные числа",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expression": {
                    "type": "string",
                    "description": "Арифметическое выражение",
                }
            },
            "required": ["expression"],
        },
    },
    {
        "name": "rawg_lookup",
        "description": "Краткая справка по игре через API RAWG (нужен RAWG_API_KEY при ошибках доступа)",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Название игры для поиска",
                }
            },
            "required": ["query"],
        },
    },
    {
        "name": "steam_store_lookup",
        "description": (
            "Справка по игре в Steam: поиск по магазину и карточка приложения. "
            "Без API-ключа; только игры, представленные в Steam."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Название игры для поиска в Steam",
                }
            },
            "required": ["query"],
        },
    },
    {
        "name": "crypto_price",
        "description": "Текущая цена криптовалюты в USD через CoinGecko (публичный API)",
        "inputSchema": {
            "type": "object",
            "properties": {
                "coin_id": {
                    "type": "string",
                    "description": "Идентификатор CoinGecko, например bitcoin, ethereum",
                }
            },
            "required": ["coin_id"],
        },
    },
    {
        "name": "translate",
        "description": "Перевод текста через публичный экземпляр LibreTranslate",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "source": {
                    "type": "string",
                    "description": "Код языка источника (auto — авто, если сервер поддерживает)",
                },
                "target": {
                    "type": "string",
                    "description": "Код целевого языка, например ru, en",
                },
            },
            "required": ["text", "target"],
        },
    },
]


async def _rawg_lookup(query: str) -> dict[str, Any]:
    key = os.environ.get("RAWG_API_KEY", "").strip()
    q = query.strip()
    if not q:
        raise ValueError("Пустой запрос")
    params: dict[str, str] = {"search": q, "page_size": "5"}
    if key:
        params["key"] = key
    url = "https://api.rawg.io/api/games"
    async with httpx.AsyncClient(timeout=20.0) as client:
        r = await client.get(url, params=params)
    if r.status_code == 401 or r.status_code == 403:
        return {
            "error": "RAWG отклонил запрос. Задайте RAWG_API_KEY в .env (ключ с rawg.io).",
            "results": [],
        }
    r.raise_for_status()
    data = r.json()
    results = []
    for item in data.get("results", [])[:5]:
        results.append(
            {
                "name": item.get("name"),
                "released": item.get("released"),
                "rating": item.get("rating"),
                "platforms": [
                    p.get("platform", {}).get("name")
                    for p in (item.get("platforms") or [])
                    if isinstance(p, dict)
                ],
            },
        )
    return {"query": q, "results": results}


def _steam_strip_html(text: str | None) -> str:
    """Убирает простые HTML-теги из описаний Steam (остаточная разметка)."""
    if not text:
        return ""
    s = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", s).strip()


async def _steam_store_lookup(query: str) -> dict[str, Any]:
    """
    Поиск игры через публичные эндпоинты Steam Store (ключ не нужен).

    Документация неофициальная: storesearch + appdetails.
    """
    q = query.strip()
    if not q:
        raise ValueError("Пустой запрос")
    search_url = "https://store.steampowered.com/api/storesearch/"
    params = {"term": q, "l": "english", "cc": "US"}
    async with httpx.AsyncClient(timeout=25.0) as client:
        sr = await client.get(search_url, params=params)
    sr.raise_for_status()
    payload = sr.json()
    items = payload.get("items") or []
    candidates = [it for it in items if isinstance(it, dict) and it.get("type") == "app"]
    if not candidates:
        return {"query": q, "error": "В Steam по запросу ничего не найдено.", "game": None}
    ql = q.lower()
    chosen = None
    for it in candidates:
        name = str(it.get("name", ""))
        if name.lower() == ql:
            chosen = it
            break
    if chosen is None:
        chosen = candidates[0]
    app_id = chosen.get("id")
    if app_id is None:
        return {"query": q, "error": "Не удалось определить appid.", "game": None}
    detail_url = "https://store.steampowered.com/api/appdetails"
    async with httpx.AsyncClient(timeout=25.0) as client:
        dr = await client.get(detail_url, params={"appids": app_id, "l": "english"})
    dr.raise_for_status()
    root = dr.json()
    entry = root.get(str(app_id))
    if not entry or not entry.get("success"):
        return {
            "query": q,
            "error": "Steam не вернул данные по приложению.",
            "steam_appid": app_id,
        }
    data = entry.get("data") or {}
    genres = [g.get("description") for g in (data.get("genres") or []) if isinstance(g, dict)]
    meta = data.get("metacritic") or {}
    rel = data.get("release_date") or {}
    price = data.get("price_overview") or {}
    game = {
        "name": data.get("name"),
        "steam_appid": data.get("steam_appid"),
        "url": f"https://store.steampowered.com/app/{app_id}/",
        "short_description": _steam_strip_html(data.get("short_description")),
        "developers": data.get("developers"),
        "publishers": data.get("publishers"),
        "genres": genres,
        "release_date": rel.get("date"),
        "coming_soon": rel.get("coming_soon"),
        "metacritic_score": meta.get("score"),
        "is_free": data.get("is_free"),
        "website": data.get("website"),
    }
    if price:
        game["price_overview"] = {
            "currency": price.get("currency"),
            "final_formatted": price.get("final_formatted"),
            "discount_percent": price.get("discount_percent"),
        }
    return {"query": q, "game": game}


async def _crypto_price(coin_id: str) -> dict[str, Any]:
    cid = coin_id.strip().lower()
    if not cid:
        raise ValueError("coin_id не может быть пустым")
    url = "https://api.coingecko.com/api/v3/simple/price"
    params = {"ids": cid, "vs_currencies": "usd"}
    async with httpx.AsyncClient(timeout=20.0) as client:
        r = await client.get(url, params=params)
    r.raise_for_status()
    data = r.json()
    if cid not in data:
        return {
            "coin_id": cid,
            "error": "Монета не найдена. Проверьте идентификатор (например bitcoin).",
        }
    return {"coin_id": cid, "usd": data[cid].get("usd")}


async def _translate(text: str, target: str, source: str | None) -> dict[str, Any]:
    text = text.strip()
    if not text:
        raise ValueError("Пустой text")
    tgt = target.strip()
    src = (source or "auto").strip()
    base = os.environ.get("LIBRETRANSLATE_URL", "https://libretranslate.com").rstrip("/")
    payload = {"q": text, "source": src, "target": tgt, "format": "text"}
    api_key = os.environ.get("LIBRETRANSLATE_API_KEY", "").strip()
    if api_key:
        payload["api_key"] = api_key
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.post(f"{base}/translate", json=payload)
    if r.status_code >= 400:
        return {
            "error": f"LibreTranslate HTTP {r.status_code}",
            "detail": r.text[:500],
        }
    data = r.json()
    return {
        "translated": data.get("translatedText"),
        "source_detected": data.get("detectedLanguage"),
    }


def _normalize_genre_for_db(genre: str) -> tuple[str, str | None]:
    """
    Сопоставляет человеческие формулировки с полем genre в SQLite (короткие теги).

    Возвращает строку для поиска и опциональную подсказку для финального ответа пользователю.
    """
    raw = genre.strip()
    if not raw:
        return raw, None
    g = raw.lower()
    if re.search(r"mmorpg|мморпг", g):
        return "MMORPG", None
    if re.search(
        r"\brpg\b|рпг|ролевой|ролевая|ролевые|классическ"
        r"|экшен.?.?(рпг|rpg)|action.?.?rpg"
        r"|тактическ|изометр|пошагов.?.?боев",
        g,
    ):
        note = (
            "В базе жанры заданы кратко (например «RPG»). "
            "Подтип из запроса сопоставлен с поиском по «RPG» — это не значит, что в каталоге нет RPG."
        )
        return "RPG", note
    if re.search(r"\bmoba\b|моба", g):
        return "MOBA", None
    return raw, None


async def execute_tool(name: str, arguments: dict[str, Any]) -> Any:
    """Диспетчер вызовов инструментов по имени."""
    args = arguments or {}
    if name == "list_games":
        return {"games": db.list_games()}
    if name == "find_game":
        return {"games": db.find_game_by_name(str(args.get("name", "")))}
    if name == "find_games_by_platform":
        return {"games": db.find_games_by_platform(str(args.get("platform", "")))}
    if name == "find_games_by_genre":
        raw_g = str(args.get("genre", ""))
        norm, note = _normalize_genre_for_db(raw_g)
        games = db.find_games_by_genre(norm)
        payload: dict[str, Any] = {
            "games": games,
            "genre_requested": raw_g,
            "genre_searched": norm,
        }
        if note:
            payload["search_note"] = note
        return payload
    if name == "find_games_by_status":
        return {"games": db.find_games_by_status(str(args.get("status", "")))}
    if name == "add_game":
        rec = db.add_game(
            title=str(args.get("title", "")),
            platform=str(args.get("platform", "")),
            genre=str(args.get("genre", "")),
            status=str(args.get("status", "в библиотеке")),
            hours_played=float(args.get("hours_played", 0) or 0),
            rating=float(args["rating"]) if args.get("rating") is not None else None,
            notes=str(args["notes"]) if args.get("notes") else None,
        )
        return {"game": rec}
    if name == "calculate":
        return safe_calculate(str(args.get("expression", "")))
    if name == "rawg_lookup":
        return await _rawg_lookup(str(args.get("query", "")))
    if name == "steam_store_lookup":
        return await _steam_store_lookup(str(args.get("query", "")))
    if name == "crypto_price":
        return await _crypto_price(str(args.get("coin_id", "")))
    if name == "translate":
        return await _translate(
            str(args.get("text", "")),
            str(args.get("target", "")),
            str(args["source"]) if args.get("source") is not None else None,
        )
    raise ValueError(f"Неизвестный инструмент: {name}")
