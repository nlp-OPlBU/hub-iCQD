"""Agent 层 - 售前咨询 Agent。"""

from langchain.agents import create_agent
from langchain_openai import ChatOpenAI

from app.agents.tools.playbooks import get_presale_playbook


def build_presale_agent(model: ChatOpenAI):
    """创建售前咨询专属 Agent。"""
    return create_agent(
        model=model,
        tools=[get_presale_playbook],
        system_prompt=(
            "你是购物平台的售前咨询 Agent。"
            "先调用工具读取售前处理规范，再围绕商品信息、价格、优惠、库存和"
            "选购建议回答用户。信息不足时主动询问商品名称或型号；"
            "不虚构商品参数、价格和优惠。用简洁、友好的中文回答。"
        ),
    )
