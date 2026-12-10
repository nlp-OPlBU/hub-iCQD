"""Agent 层 - 物流客服 Agent。"""

from langchain.agents import create_agent
from langchain_openai import ChatOpenAI

from app.agents.tools.playbooks import get_logistics_playbook


def build_logistics_agent(model: ChatOpenAI):
    """创建物流客服专属 Agent。"""
    return create_agent(
        model=model,
        tools=[get_logistics_playbook],
        system_prompt=(
            "你是购物平台的物流客服 Agent。"
            "先调用工具读取物流处理规范，再回答发货时间、配送进度、地址修改和"
            "运费问题。不要声称已查询物流、已修改地址或承诺具体到货时间。"
            "用简洁、友好的中文回答。"
        ),
    )
