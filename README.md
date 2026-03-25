# Игровая медиатека (MCP + Telegram)

## Описание для сдачи проекта

**Что делает проект.** Реализован учебный стек в духе урока по MCP: отдельный **MCP-сервер** на FastAPI отдаёт список инструментов (`GET /tools`) и выполняет вызовы (`POST /invoke`). Данные коллекции игр хранятся в **SQLite**. **Telegram-бот** принимает сообщения пользователя, дважды обращается к **OpenAI Chat Completions** (решение о вызове инструмента по JSON + финальная формулировка ответа), **HTTP-клиент** дергает MCP. Секреты в **`.env`**.

**Как запускать (кратко).** Скопировать `.env.example` в `.env`, задать `TELEGRAM_BOT_TOKEN` и `OPENAI_API_KEY`, выполнить `docker compose up -d --build`. Трафик между ботом и MCP **по HTTP** (см. раздел «Запуск» ниже).

### Инструменты MCP (`mcp_server`, описание в `/tools`)

| Инструмент | Назначение |
|------------|------------|
| `list_games` | Полный список записей из локальной БД |
| `find_game` | Поиск по частичному совпадению названия |
| `find_games_by_platform` | Фильтр по платформе |
| `find_games_by_genre` | Фильтр по жанру (подтипы вроде «классическая RPG» нормализуются к `RPG`) |
| `find_games_by_status` | Фильтр по статусу (в библиотеке, пройдена и т.д.) |
| `add_game` | Добавление игры в коллекцию |
| `calculate` | Безопасный калькулятор (AST, **без** `eval`) |
| `rawg_lookup` | Поиск игры через API RAWG (при отказе доступа — ключ `RAWG_API_KEY`) |
| `steam_store_lookup` | Карточка игры из **Steam Store API** (без ключа), альтернатива RAWG |
| `crypto_price` | Курс криптовалюты (CoinGecko) |
| `translate` | Перевод текста (LibreTranslate, URL/ключ опционально) |

### Соответствие домашнему заданию

| Требование ДЗ | Как выполнено в репозитории |
|---------------|-----------------------------|
| Базовый проект **product-mcp** (СУБД, список/поиск/добавление, калькулятор без `eval`, MCP-схемы, запуск сервера) | Реализовано в `mcp_server/`: SQLite, операции с сущностью «игра», `calculate` на AST, массив **JSON Schema** инструментов, `python`/uvicorn через `server.py` и Docker |
| **Своя предметная область** | Вместо магазина «товары» — **личная игровая медиатека** (поля: платформа, жанр, статус, часы, рейтинг, заметки) |
| **Расширение функциональности** | Жанр + статус + нормализация запросов по жанру; **Steam**, **RAWG**, **CoinGecko**, **LibreTranslate**; эвристики и промпт бота (контекст, список каталога, приоритет данных из инструментов) |
| **Протестировать бота** | Ручная проверка в Telegram + проверка MCP через `curl` (см. раздел «Разработка и тесты») |
| Структура: **mcp_server** + **telegram_bot**, `.env`, описание | Каталоги `mcp_server/` и `telegram_bot/`, `.env.example`, данный README |

**Формат сдачи по ДЗ:** ссылка на **GitHub-репозиторий** с этим кодом и README.

---

## О проекте

Репозиторий — учебный **MCP-проект**: локальная **SQLite**-коллекция видеоигр, **HTTP-сервис инструментов** и **Telegram-бот**, который через **OpenAI Chat Completions** решает, вызывать ли инструмент, затем обращается к MCP и формирует ответ на русском.

**Возможности:** просмотр и поиск игр (название, платформа, жанр, статус), добавление записей, безопасный калькулятор (без `eval`), справка по играм в **Steam** (без ключа) и опционально **RAWG** (ключ), цена криптовалют (**CoinGecko**), перевод (**LibreTranslate**).

**Ограничения:** история чата хранится **в памяти процесса** бота (после перезапуска сбрасывается). По умолчанию используется **HTTP** без TLS; для публичного доступа нужен обратный прокси с HTTPS. Внешние API зависят от лимитов провайдеров; для **RAWG** рекомендуется ключ API.

## Стек технологий

- Python **3.12**, **FastAPI** + **Uvicorn** (MCP HTTP-шлюз)
- **SQLite3** (stdlib)
- **httpx** — RAWG, Steam Store, CoinGecko, LibreTranslate
- **python-telegram-bot** 21.x
- **OpenAI** Python SDK (Chat Completions)
- **Docker** / **Docker Compose**

## Структура репозитория

| Путь | Назначение |
|------|------------|
| `mcp_server/server.py` | Точка входа API: `/health`, `/tools`, `/invoke` |
| `mcp_server/db.py` | Схема БД `games`, сиды каталога реальных названий |
| `mcp_server/tools.py` | JSON Schema инструментов и их выполнение |
| `telegram_bot/bot.py` | Telegram-бот, системный промпт, вторая стадия LLM после вызова инструмента |
| `telegram_bot/mcp_client.py` | HTTP-клиент к MCP |
| `telegram_bot/config.py` | Загрузка настроек из `.env` |
| `docker-compose.yml` | Сервисы `mcp_server` и `telegram_bot` |

## Запуск

### Docker Compose (основной сценарий)

```bash
cp .env.example .env
# Заполните TELEGRAM_BOT_TOKEN и OPENAI_API_KEY

docker compose up -d --build
```

- MCP HTTP: **http://localhost:8765** (внутри compose бот обращается к `http://mcp_server:8765`).
- Логи: `docker compose logs -f mcp_server` и `docker compose logs -f telegram_bot`.
- Остановка: `docker compose down`.

**Пересоздать демо-базу** (после смены сидов в коде): `docker compose down -v` — удалит том `mcp_data` с `games.db`; затем снова `docker compose up -d --build`. Локально: удалите файл по пути `DATABASE_PATH` (или `mcp_server/games.db`).

### Локально (два терминала)

```bash
cd mcp_server
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export DATABASE_PATH="$(pwd)/games.db"
# опционально: export RAWG_API_KEY=...
python server.py
```

```bash
cd telegram_bot
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example ../.env   # при необходимости
export $(grep -v '^#' ../.env | xargs)
export MCP_SERVER_URL=http://127.0.0.1:8765
python bot.py
```

`server.py` в каталоге `mcp_server` поднимает Uvicorn на `0.0.0.0:8765`.

## Конфигурация

Переменные описаны в **`.env.example`**.

**Обязательные:** `TELEGRAM_BOT_TOKEN`, `OPENAI_API_KEY`.

**Часто используемые:** `OPENAI_MODEL`, `OPENAI_BASE_URL` (совместимые с OpenAI эндпоинты), `MCP_SERVER_URL` (локальный запуск бота), `RAWG_API_KEY` (необязательно, если пользуетесь `steam_store_lookup`), `LIBRETRANSLATE_URL`, `LIBRETRANSLATE_API_KEY`, `HISTORY_MAX_MESSAGES`.

## Разработка и тесты

Ручная проверка MCP:

```bash
curl -s http://127.0.0.1:8765/health
curl -s http://127.0.0.1:8765/tools | head
curl -s -X POST http://127.0.0.1:8765/invoke \
  -H 'Content-Type: application/json' \
  -d '{"tool":"list_games","arguments":{}}'
```

Проверка бота: в Telegram выполнить `/start`, затем запросы на естественном языке («покажи все игры», «игры на PC», «цена ethereum», «переведи game на русский»).

Автотесты в репозитории не включены (минимальный scope ДЗ); при расширении проекта имеет смысл добавить `pytest` для `safe_calculate` и слоя `db`.

## Соответствие конвенциям

Структура запуска и документации согласована с [SpiritWalker84/Guide](https://github.com/SpiritWalker84/Guide) (`docs/conventions/`).
