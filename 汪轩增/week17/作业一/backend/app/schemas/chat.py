"""数据模型层：定义前后端交互的请求 / 响应结构。"""

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    """用户发送的一条消息。"""

    session_id: str = Field(
        default="default",
        max_length=64,
        description="会话 ID，用于区分不同用户的多轮上下文",
    )
    message: str = Field(
        ...,
        min_length=1,
        max_length=1000,
        description="用户提问内容",
    )


class ResetRequest(BaseModel):
    """重置指定会话的上下文。"""

    session_id: str = Field(default="default", max_length=64)


class ChatResponse(BaseModel):
    """机器人回复及 Jev 分类结果（便于前端展示调试信息）。"""

    session_id: str
    answer: str
    is_shopping: bool
    shopping_probability: float
    category: str | None
    category_label: str | None
    category_confidence: float | None
