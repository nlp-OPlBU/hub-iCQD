"""FastAPI 接口：一个 /api/chat 就够前端用，健康检查暴露路由阈值与配置状态。"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .chat import ChatBot
from .config import PROJECT_ROOT, settings

WEB_DIR = PROJECT_ROOT / "web"

app = FastAPI(title="星野商城 · 购物对话机器人", version="1.0.0")
bot = ChatBot(settings)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: str = Field(default="default", max_length=64)


class ChatResponse(BaseModel):
    reply: str
    session_id: str
    agent: str | None
    tool_calls: list[dict]
    rounds: int
    latency_ms: float
    decision: dict


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "jev_configured": settings.jev_configured,
        "llm_configured": settings.llm_configured,
        "jev_model": settings.jev_model,
        "llm_model": settings.llm_model,
        "thresholds": {
            "shop": settings.shop_threshold,
            "category": settings.category_threshold,
        },
    }


@app.post("/api/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> dict:
    try:
        result = bot.chat(request.message, request.session_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return result.to_dict()


@app.post("/api/reset")
def reset(session_id: str = "default") -> dict:
    bot.reset(session_id)
    return {"ok": True, "session_id": session_id}


@app.get("/")
def index() -> FileResponse:
    path = WEB_DIR / "index.html"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="web/index.html 不存在")
    return FileResponse(path)


if WEB_DIR.is_dir():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")
