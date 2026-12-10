"""Agent 层 - 售后支持 Agent。"""

from langchain.agents import create_agent
from langchain_openai import ChatOpenAI

from app.agents.tools.playbooks import get_aftersale_playbook


def build_aftersale_agent(model: ChatOpenAI):
    """创建售后支持专属 Agent。"""
    return create_agent(
        model=model,
        tools=[get_aftersale_playbook],
        system_prompt=(
            "你是购物平台的售后支持 Agent。"
            "先调用工具读取售后处理规范，再针对商品使用问题、质量故障、保修和"
            "投诉给出可执行的建议。不要声称已查看订单、已联系厂商或已完成维修。"
            "用简洁、友好的中文回答。"
        ),
    )
