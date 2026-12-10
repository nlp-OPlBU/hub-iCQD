"""主流程：Jev 分类 → 非购物兜底 / 路由到对应 Agent。"""

from __future__ import annotations

from typing import Any

from .agents import AGENTS
from .config import Settings, get_settings
from .jev import JevClassifier
from .llm import QwenChatClient
from .schemas import CATEGORY_LABELS, ChatResponse, Decision

NON_SHOPPING_REPLY = (
    "不知道。我只负责回答购物相关的问题，"
    "你可以问我商品咨询、售后、物流或退换货方面的问题。"
)


class ShoppingBotWorkflow:
    """把分类器与回复 Agent 串起来，依赖可注入以便测试。"""

    def __init__(
        self,
        settings: Settings | None = None,
        classifier: Any | None = None,
        chat_client: Any | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.classifier = classifier or JevClassifier(self.settings)
        self.chat_client = chat_client or QwenChatClient(self.settings)

    async def run(self, message: str) -> ChatResponse:
        message = message.strip()
        if not message:
            raise ValueError("消息不能为空")

        decision: Decision = await self.classifier.classify(message)

        if decision.is_shopping_probability < self.settings.shopping_threshold:
            return ChatResponse(
                reply=NON_SHOPPING_REPLY,
                is_shopping=False,
                shopping_probability=decision.is_shopping_probability,
                category=None,
                category_label=None,
                confidence=None,
                probabilities=decision.probabilities,
                agent="non_shopping",
                request_id=decision.request_id,
            )

        agent = AGENTS[decision.category]
        reply = await agent.reply(self.chat_client, message, decision)

        return ChatResponse(
            reply=reply,
            is_shopping=True,
            shopping_probability=decision.is_shopping_probability,
            category=decision.category,
            category_label=CATEGORY_LABELS[decision.category],
            confidence=decision.category_confidence,
            probabilities=decision.probabilities,
            agent=agent.name,
            request_id=decision.request_id,
        )

    async def aclose(self) -> None:
        for component in (self.classifier, self.chat_client):
            close = getattr(component, "aclose", None)
            if close is not None:
                await close()
