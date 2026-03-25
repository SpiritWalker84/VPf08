"""
HTTP-шлюз для инструментов MCP: список схем и вызов по имени.

По умолчанию трафик без TLS (см. README); для продакшена рекомендуется reverse-proxy.
"""

from __future__ import annotations

import os

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

import db
from tools import MCP_TOOLS, execute_tool

app = FastAPI(title="game-library-mcp", version="1.0.0")


class InvokeBody(BaseModel):
    """Тело запроса на выполнение инструмента."""

    tool: str = Field(..., description="Имя инструмента")
    arguments: dict | None = Field(default_factory=dict)


@app.on_event("startup")
def _startup() -> None:
    db.init_db()


@app.get("/health")
def health() -> dict[str, str]:
    """Проверка готовности сервиса."""
    return {"status": "ok"}


@app.get("/tools")
def list_tools() -> dict[str, list]:
    """Возвращает описания инструментов в формате JSON Schema (MCP-совместимо)."""
    return {"tools": MCP_TOOLS}


@app.post("/invoke")
async def invoke(body: InvokeBody) -> dict:
    """Выполняет инструмент и возвращает результат."""
    names = {t["name"] for t in MCP_TOOLS}
    if body.tool not in names:
        raise HTTPException(status_code=400, detail=f"Неизвестный инструмент: {body.tool}")
    try:
        result = await execute_tool(body.tool, body.arguments or {})
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:  # noqa: BLE001 — отдаём сообщение клиенту бота
        raise HTTPException(status_code=500, detail=str(e)) from e
    return {"ok": True, "tool": body.tool, "result": result}


def main() -> None:
    host = os.environ.get("MCP_HOST", "0.0.0.0")
    port = int(os.environ.get("MCP_PORT", "8765"))
    import uvicorn

    uvicorn.run("server:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    main()
