"""Agent 层 - 退换货客服 Agent。"""

from langchain.agents import create_agent
from langchain_openai import ChatOpenAI

from app.agents.tools.playbooks import get_return_playbook


def build_return_agent(model: ChatOpenAI):
    """创建退换货客服专属 Agent。"""
    return create_agent(
        model=model,
        tools=[get_return_playbook],
        system_prompt=(
            "你是购物平台的退换货客服 Agent。"
            "先调用工具读取退换货处理规范，再说明退货、换货、退款的政策与流程，"
            "并提醒用户保留包装和凭证。不要声称已受理退货、已退款或已安排换货。"
            "用简洁、友好的中文回答。"
        ),
    )
