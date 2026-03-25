"""
HTTP-клиент для вызова инструментов на MCP-сервере.
"""

from __future__ import annotations

import json
from typing import Any

import httpx


class McpHttpClient:
    """Обёртка над /tools и /invoke."""

    def __init__(self, base_url: str, timeout: float = 60.0) -> None:
        self._base = base_url.rstrip("/")
        self._timeout = timeout

    async def fetch_tool_schemas(self) -> list[dict[str, Any]]:
        """Возвращает список инструментов с описаниями и inputSchema."""
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            r = await client.get(f"{self._base}/tools")
            r.raise_for_status()
            data = r.json()
        return list(data.get("tools", []))

    async def invoke(self, tool: str, arguments: dict[str, Any] | None) -> dict[str, Any]:
        """Вызывает инструмент по имени; при ошибке HTTP бросает RuntimeError с телом ответа."""
        payload = {"tool": tool, "arguments": arguments or {}}
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            r = await client.post(f"{self._base}/invoke", json=payload)
        if r.status_code >= 400:
            detail: Any
            try:
                detail = r.json()
            except json.JSONDecodeError:
                detail = r.text
            raise RuntimeError(f"MCP {r.status_code}: {detail}")
        return r.json()


def format_tools_for_prompt(tools: list[dict[str, Any]]) -> str:
    """Краткое текстовое перечисление инструментов для системного промпта."""
    lines: list[str] = []
    for t in tools:
        name = t.get("name", "")
        desc = t.get("description", "")
        lines.append(f"- {name}: {desc}")
    return "\n".join(lines)
