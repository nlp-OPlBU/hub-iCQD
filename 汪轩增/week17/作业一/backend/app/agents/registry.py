"""Agent 层 - 注册表：把 Jev 分类结果映射到对应的专属 Agent。"""

from langchain_openai import ChatOpenAI

from app.agents.aftersale_agent import build_aftersale_agent
from app.agents.logistics_agent import build_logistics_agent
from app.agents.presale_agent import build_presale_agent
from app.agents.return_agent import build_return_agent


# Jev 的 choice 选项名 → 中文标签，供前端展示。
CATEGORY_LABELS = {
    "presale": "售前",
    "aftersale": "售后",
    "logistics": "物流",
    "return": "退换货",
}


def build_agent_registry(model: ChatOpenAI) -> dict:
    """创建四类购物问题各自的 Agent，并返回 {类别: Agent} 映射。"""
    return {
        "presale": build_presale_agent(model),
        "aftersale": build_aftersale_agent(model),
        "logistics": build_logistics_agent(model),
        "return": build_return_agent(model),
    }
