"""
Загрузка настроек из окружения и .env (секреты не хранятся в коде).
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    """Параметры бота и внешних сервисов."""

    telegram_token: str
    openai_api_key: str
    openai_base_url: str | None
    openai_model: str
    mcp_server_url: str
    history_max_messages: int


def get_settings() -> Settings:
    """Читает обязательные переменные; бросает ValueError при отсутствии."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise ValueError("Задайте TELEGRAM_BOT_TOKEN в .env")
    okey = os.environ.get("OPENAI_API_KEY", "").strip()
    if not okey:
        raise ValueError("Задайте OPENAI_API_KEY в .env")
    base = os.environ.get("OPENAI_BASE_URL", "").strip() or None
    model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini").strip()
    mcp = os.environ.get("MCP_SERVER_URL", "http://localhost:8765").strip().rstrip("/")
    hist = int(os.environ.get("HISTORY_MAX_MESSAGES", "20"))
    return Settings(
        telegram_token=token,
        openai_api_key=okey,
        openai_base_url=base,
        openai_model=model,
        mcp_server_url=mcp,
        history_max_messages=hist,
    )
