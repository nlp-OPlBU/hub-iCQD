"""FastAPI 入口：提供 /api/chat、/api/health 与静态网页。

启动：
    python server.py
    # 或 uvicorn server:app --reload --port 8017
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Callable

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from shopping_bot.config import get_settings
from shopping_bot.jev import JevError, JevNotConfiguredError
from shopping_bot.llm import LLMError, LLMNotConfiguredError
from shopping_bot.schemas import ChatRequest, ChatResponse
from shopping_bot.workflow import ShoppingBotWorkflow

STATIC_DIR = Path(__file__).resolve().parent / "static"
WorkflowFactory = Callable[[], Any]

settings = get_settings()
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)


def create_app(workflow_factory: WorkflowFactory | None = None) -> FastAPI:
    """工厂函数便于测试注入假 workflow。"""
    state: dict[str, Any] = {}

    def get_workflow() -> Any:
        if "workflow" not in state:
            state["workflow"] = (
                workflow_factory() if workflow_factory else ShoppingBotWorkflow(settings)
            )
        return state["workflow"]

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        workflow = state.get("workflow")
        close = getattr(workflow, "aclose", None)
        if close is not None:
            await close()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Jev 判断是否购物/类型 → 对应 Agent 使用 qwen-plus 回复。",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    async def health() -> dict[str, object]:
        return {
            "status": "ok",
            "jev_model": settings.jev_model,
            "qwen_model": settings.qwen_model,
            "shopping_threshold": settings.shopping_threshold,
            "configured": settings.is_configured,
        }

    @app.post("/api/chat", response_model=ChatResponse)
    async def chat(payload: ChatRequest) -> ChatResponse:
        try:
            return await get_workflow().run(payload.message)
        except (JevNotConfiguredError, LLMNotConfiguredError) as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except JevError as exc:
            logger.warning("Jev failed: %s", exc)
            raise HTTPException(
                status_code=502,
                detail="意图判断服务暂时不可用，请稍后重试。",
            ) from exc
        except LLMError as exc:
            logger.warning("LLM failed: %s", exc)
            raise HTTPException(
                status_code=502,
                detail="回复生成服务暂时不可用，请稍后重试。",
            ) from exc
        except Exception as exc:
            logger.exception("Chat request failed")
            raise HTTPException(
                status_code=502,
                detail="服务暂时不可用，请稍后重试。",
            ) from exc

    app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")
    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8017)
