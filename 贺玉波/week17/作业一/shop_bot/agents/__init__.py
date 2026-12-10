"""八类购物 Agent 的工厂。"""

from __future__ import annotations

from ..config import Settings
from ..llm import LLMClient
from .account import AccountAgent
from .aftersale import AftersaleAgent
from .base import AgentReply, BaseAgent
from .complaint import ComplaintAgent
from .logistics import LogisticsAgent
from .payment import PaymentAgent
from .presale import PresaleAgent
from .promotion import PromotionAgent
from .returns import ReturnsAgent

AGENT_CLASSES = {
    "presale": PresaleAgent,
    "promotion": PromotionAgent,
    "payment": PaymentAgent,
    "logistics": LogisticsAgent,
    "aftersale": AftersaleAgent,
    "returns": ReturnsAgent,
    "account": AccountAgent,
    "complaint": ComplaintAgent,
}


def build_agents(llm: LLMClient, settings: Settings) -> dict[str, BaseAgent]:
    return {
        name: agent_class(llm, settings)
        for name, agent_class in AGENT_CLASSES.items()
    }


__all__ = [
    "AGENT_CLASSES",
    "AgentReply",
    "BaseAgent",
    "build_agents",
]
