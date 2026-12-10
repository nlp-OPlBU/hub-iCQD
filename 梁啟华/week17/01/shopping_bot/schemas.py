"""数据模型：意图分类结果与 API 请求/响应。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

# 四个购物意图类型，同时也是 Jev choice 问题的选项名。
Category = Literal["pre_sale", "after_sale", "logistics", "return_exchange"]

CATEGORIES: tuple[Category, ...] = (
    "pre_sale",
    "after_sale",
    "logistics",
    "return_exchange",
)

CATEGORY_LABELS: dict[str, str] = {
    "pre_sale": "售前咨询",
    "after_sale": "售后支持",
    "logistics": "物流查询",
    "return_exchange": "退换货",
}


@dataclass(frozen=True)
class Decision:
    """Jev 一次前向返回的决策结果。"""

    is_shopping_probability: float
    category: Category
    category_confidence: float
    probabilities: dict[str, float] = field(default_factory=dict)
    request_id: str = ""
    raw: dict[str, Any] = field(default_factory=dict, repr=False, compare=False)


class ChatRequest(BaseModel):
    """对话接口的请求体。"""

    message: str = Field(min_length=1, max_length=4000)

    @field_validator("message")
    @classmethod
    def strip_message(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("消息不能为空")
        return value


class ChatResponse(BaseModel):
    """统一响应：回复文本 + 分类结果。"""

    reply: str
    is_shopping: bool
    shopping_probability: float = Field(ge=0.0, le=1.0)
    category: Category | None = None
    category_label: str | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    probabilities: dict[str, float] = Field(default_factory=dict)
    agent: str
    request_id: str = ""
