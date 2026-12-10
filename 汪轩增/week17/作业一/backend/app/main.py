"""后端入口：注册路由，并托管前端静态页面。

启动方式（在 backend 目录下）：
    python run.py
或：
    uvicorn app.main:app --reload --port 8000
"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.routes.chat import router as chat_router


# main.py 位于 作业一/backend/app/，向上 2 级即项目根目录。
FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"

app = FastAPI(
    title="购物客服机器人",
    description="Jev 意图识别 + 多 Agent 分层示例",
    version="1.0.0",
)

# 开发阶段允许跨域；若前端由本服务托管，可删掉这段。
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# 业务接口：/api/chat、/api/chat/reset
app.include_router(chat_router)


@app.get("/api/health", tags=["system"])
def health_check() -> dict:
    """健康检查。"""
    return {"status": "ok"}


# 前端静态页面挂在根路径，必须在 API 路由注册之后。
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
