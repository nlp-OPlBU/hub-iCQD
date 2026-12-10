"""购物多 Agent 对话机器人核心编排逻辑。"""

from dataclasses import dataclass
from typing import Optional

from agents import create_chat_model, create_shopping_agents, extract_agent_reply
from jev_router import JEVShoppingRouter, RouteDecision

NON_SHOPPING_REPLY = "不知道"


@dataclass
class ChatReply:
    """单轮对话的完整返回结果（包含路由详情与最终回复）。"""

    reply: str
    decision: RouteDecision
    agent_name: str


class ShoppingChatbot:
    """串联 JEV 云端路由与 4 个独立购物领域 Agent 的对话机器人。"""

    def __init__(
        self,
        router: Optional[JEVShoppingRouter] = None,
        max_history_turns: int = 4,
    ) -> None:
        self.router = router or JEVShoppingRouter()
        self.chat_model = create_chat_model()
        self.agents = create_shopping_agents(self.chat_model)
        self.max_history_turns = max_history_turns
        self.history: list[dict[str, str]] = []

    def reset(self) -> None:
        """清空多轮对话历史。"""
        self.history.clear()

    def _recent_history(self) -> list[dict[str, str]]:
        if self.max_history_turns <= 0:
            return []
        return self.history[-(self.max_history_turns * 2) :]

    def chat(self, user_message: str) -> ChatReply:
        """处理单条用户输入：先经 JEV 判断，非购物直接回复“不知道”，否则交给对应领域 Agent。"""
        text = user_message.strip()
        recent = self._recent_history()

        decision = self.router.route(text, recent_history=recent)

        # 非购物相关或未命中四类购物意图 -> 短路返回“不知道”
        if not decision.is_shopping or decision.category not in self.agents:
            return ChatReply(
                reply=NON_SHOPPING_REPLY,
                decision=decision,
                agent_name="非购物拦截（短路返回）",
            )

        agent_name, specialist_agent = self.agents[decision.category]
        messages = [*recent, {"role": "user", "content": text}]
        result = specialist_agent.invoke({"messages": messages})
        reply_text = extract_agent_reply(result)

        self.history.append({"role": "user", "content": text})
        self.history.append({"role": "assistant", "content": reply_text})

        return ChatReply(
            reply=reply_text,
            decision=decision,
            agent_name=agent_name,
        )
