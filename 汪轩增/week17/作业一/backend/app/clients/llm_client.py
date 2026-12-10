"""客户端层：创建对话模型（DashScope OpenAI 兼容接口）。"""

from langchain_openai import ChatOpenAI

from app.core.config import Settings


def create_chat_model(settings: Settings) -> ChatOpenAI:
    """创建供各业务 Agent 共用的对话模型实例。"""
    return ChatOpenAI(
        model=settings.chat_model,
        api_key=settings.dashscope_api_key,
        base_url=settings.chat_base_url,
        temperature=0.3,
        timeout=settings.request_timeout,
    )
