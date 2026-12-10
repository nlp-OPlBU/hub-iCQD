"""对话编排：jev 判类 → 选 Agent → 生成回答，CLI 与 FastAPI 共用这一份逻辑。

顺序固定，每一步都可单独观测：
1. Router 产出 reject / clarify / route 三选一；
2. reject 直接回“我不知道”，不进任何 Agent；
3. clarify 只追问一次，第二次仍模糊则按最高概率类目路由，避免死循环；
4. route 调对应 Agent，工具调用轨迹原样回传给前端展示。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from .agents import build_agents
from .config import Settings, settings as default_settings
from .jev import JevClient
from .llm import LLMClient, LLMError
from .router import CLARIFY_REPLY, REJECT_REPLY, RouteDecision, Router
from .session import SessionStore


@dataclass
class ChatResult:
    reply: str
    decision: RouteDecision
    session_id: str
    agent: str | None = None
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    rounds: int = 0
    latency_ms: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "reply": self.reply,
            "session_id": self.session_id,
            "agent": self.agent,
            "tool_calls": self.tool_calls,
            "rounds": self.rounds,
            "latency_ms": self.latency_ms,
            "decision": self.decision.to_dict(),
        }


class ChatBot:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or default_settings
        self.jev = JevClient(self.settings)
        self.router = Router(self.jev, self.settings)
        self.llm = LLMClient(self.settings)
        self.sessions = SessionStore(self.settings.max_history_messages)
        self.agents = build_agents(self.llm, self.settings)

    def chat(self, message: str, session_id: str = "default") -> ChatResult:
        text = (message or "").strip()
        if not text:
            raise ValueError("消息不能为空")

        started = time.perf_counter()
        session = self.sessions.get(session_id)
        history = list(session.messages)

        decision = self.router.decide(text, history)
        session.add("user", text, self.settings.max_history_messages)

        agent_name: str | None = None
        tool_calls: list[dict[str, Any]] = []
        rounds = 0

        if decision.kind == "reject":
            reply = REJECT_REPLY
            session.clarify_count = 0
        elif decision.kind == "clarify" and session.clarify_count == 0:
            session.clarify_count = 1
            reply = CLARIFY_REPLY
        else:
            if decision.kind == "clarify":
                # 第二次仍不明确：不再追问，按最高概率类目兜住
                top = decision.category or self._top_category(decision)
                if top is None:
                    reply = REJECT_REPLY
                    session.clarify_count = 0
                    return self._finish(reply, decision, session_id, started)
                decision.kind = "route"
                decision.category = top
                decision.reason += "；二次澄清仍模糊，按最高概率类目路由"

            session.clarify_count = 0
            agent_name = decision.category
            agent = self.agents[agent_name]
            try:
                reply_obj = agent.reply(text, history)
                reply = reply_obj.text[: self.settings.max_reply_chars]
                tool_calls = reply_obj.tool_calls
                rounds = reply_obj.rounds
            except LLMError as exc:
                reply = (
                    f"抱歉，回答服务暂时不可用（{exc}）。"
                    "路由判断已完成，可以先按上面的类目确认信息。"
                )

        session.last_category = decision.category
        return self._finish(reply, decision, session_id, started, agent_name, tool_calls, rounds)

    def _top_category(self, decision: RouteDecision) -> str | None:
        if decision.probabilities:
            return max(decision.probabilities, key=decision.probabilities.get)
        return None

    def _finish(
        self,
        reply: str,
        decision: RouteDecision,
        session_id: str,
        started: float,
        agent_name: str | None = None,
        tool_calls: list[dict[str, Any]] | None = None,
        rounds: int = 0,
    ) -> ChatResult:
        session = self.sessions.get(session_id)
        session.add("assistant", reply, self.settings.max_history_messages)
        return ChatResult(
            reply=reply,
            decision=decision,
            session_id=session_id,
            agent=agent_name,
            tool_calls=tool_calls or [],
            rounds=rounds,
            latency_ms=round((time.perf_counter() - started) * 1000, 1),
        )

    def reset(self, session_id: str = "default") -> None:
        self.sessions.reset(session_id)
