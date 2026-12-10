"""服务层：编排一次完整对话 —— 分类 → 路由 → 专属 Agent → 回复。"""

import json
from dataclasses import dataclass

from app.agents.registry import CATEGORY_LABELS
from app.services.classification_service import ClassificationService


UNKNOWN_ANSWER = "不知道"


@dataclass(frozen=True)
class ChatReply:
    """一次对话的结果及可观测的分类信息。"""

    answer: str
    is_shopping: bool
    shopping_probability: float
    category: str | None
    category_label: str | None
    category_confidence: float | None


class ChatService:
    """对话业务服务：维护会话历史并调度对应 Agent。"""

    def __init__(
        self,
        classifier: ClassificationService,
        agents: dict,
        max_history_messages: int = 8,
    ) -> None:
        self._classifier = classifier
        self._agents = agents
        self._max_history_messages = max_history_messages
        # 简单的进程内多轮上下文：{session_id: [message, ...]}
        self._histories: dict[str, list[dict]] = {}

    def chat(self, session_id: str, question: str) -> ChatReply:
        """处理一轮用户提问。"""
        result = self._classifier.classify(question)

        if not result.is_shopping or result.category not in self._agents:
            # 非购物问题，或分不到四类之一：统一回答“不知道”。
            answer = UNKNOWN_ANSWER
        else:
            agent = self._agents[result.category]
            messages = self._history_for(session_id) + [
                {"role": "user", "content": question}
            ]
            agent_result = agent.invoke({"messages": messages})
            answer = _extract_agent_text(agent_result)

        self._remember(session_id, question, answer)

        return ChatReply(
            answer=answer,
            is_shopping=result.is_shopping,
            shopping_probability=result.shopping_probability,
            category=result.category if result.is_shopping else None,
            category_label=(
                CATEGORY_LABELS.get(result.category)
                if result.is_shopping and result.category in self._agents
                else None
            ),
            category_confidence=result.category_confidence,
        )

    def reset(self, session_id: str) -> None:
        """清空指定会话的多轮上下文。"""
        self._histories.pop(session_id, None)

    def _history_for(self, session_id: str) -> list[dict]:
        return list(self._histories.get(session_id, []))

    def _remember(self, session_id: str, question: str, answer: str) -> None:
        history = self._histories.setdefault(session_id, [])
        history.extend(
            [
                {"role": "user", "content": question},
                {"role": "assistant", "content": answer},
            ]
        )
        # 只保留最近若干条，避免上下文无限增长。
        self._histories[session_id] = history[-self._max_history_messages:]


def _extract_agent_text(agent_result: dict) -> str:
    """取出 LangChain Agent 最后一条 AI 消息的文本。"""
    for message in reversed(agent_result.get("messages", [])):
        if getattr(message, "type", None) == "ai":
            content = message.content
            if isinstance(content, str):
                return content
            return json.dumps(content, ensure_ascii=False)
    raise ValueError("Agent 没有返回 AI 消息。")
