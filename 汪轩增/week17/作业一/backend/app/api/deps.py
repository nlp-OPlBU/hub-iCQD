"""接口层 - 依赖注入：组装各层对象，供路由复用。"""

from functools import lru_cache

from fastapi import HTTPException

from app.agents.registry import build_agent_registry
from app.clients.jev_client import JevClient
from app.clients.llm_client import create_chat_model
from app.core.config import get_settings
from app.services.chat_service import ChatService
from app.services.classification_service import ClassificationService


@lru_cache(maxsize=1)
def get_chat_service() -> ChatService:
    """按“配置 → 客户端 → 服务 → Agent”的顺序组装对话服务（单例）。"""
    settings = get_settings()

    if not settings.dashscope_api_key:
        raise HTTPException(
            status_code=503,
            detail=(
                "服务未配置 DASHSCOPE_API_KEY。"
                "请在项目根目录 .env 中填写后重启后端。"
            ),
        )

    jev_client = JevClient(
        api_key=settings.dashscope_api_key,
        base_url=settings.jev_url,
        model=settings.jev_model,
        timeout=settings.request_timeout,
    )
    classifier = ClassificationService(
        jev_client=jev_client,
        threshold=settings.shopping_threshold,
    )
    model = create_chat_model(settings)
    agents = build_agent_registry(model)

    return ChatService(
        classifier=classifier,
        agents=agents,
        max_history_messages=settings.max_history_messages,
    )
