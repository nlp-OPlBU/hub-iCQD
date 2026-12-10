"""四个独立购物领域 Agent（售前、售后、物流、退换货）及其专属工具定义。"""

import json

from langchain.agents import create_agent
from langchain.tools import tool
from langchain_openai import ChatOpenAI

from config import get_chat_model_config


@tool
def get_pre_sale_playbook() -> str:
    """获取售前咨询处理规范（商品参数、尺码、库存、优惠活动）。"""
    return (
        "售前规范：1）热情专业地解答商品选购、规格参数、尺码建议和活动规则；"
        "2）未接入实时商品库时，不编造具体库存数量、实时价格或未官宣折扣；"
        "3）引导用户提供使用场景、预算或身高体重等信息以便给出更精准的选购建议。"
    )


@tool
def get_after_sale_playbook() -> str:
    """获取售后服务处理规范（质量故障、维修保修、使用指导、发票）。"""
    return (
        "售后规范：1）先安抚情绪，确认商品名称、购买时间、订单号及具体故障现象；"
        "2）对常见使用问题给出基础排查步骤，对质量故障说明保修/检测流程，并提示保留照片或视频凭证；"
        "3）未连接订单系统时，不声称已查到订单记录或已登记维修工单。"
    )


@tool
def get_logistics_playbook() -> str:
    """获取物流配送处理规范（发货时效、快递追踪、改地址、丢件催件）。"""
    return (
        "物流规范：1）常规订单 48 小时内发货，预售商品以页面展示时效为准；"
        "2）未发货前通常可尝试修改收货地址，已揽收后需联系快递拦截或改派；"
        "3）查询进度、催件或处理丢件/停滞时，引导用户提供订单号或快递单号，不编造实时物流轨迹。"
    )


@tool
def get_return_exchange_playbook() -> str:
    """获取退换货处理规范（7天无理由、换货条件、运费险、退款时效）。"""
    return (
        "退换货规范：1）大多数商品支持签收后 7 天无理由退换（需保持商品完好、不影响二次销售）；"
        "2）明确退货/换货申请路径：订单详情页选择申请售后 -> 退货退款或换货 -> 寄回商品并填写单号；"
        "3）质量问题一般由商家承担运费，非质量问题按页面运费险规则处理；"
        "4）未连接订单系统时，不承诺已发起退款或已完成换货审核。"
    )


def create_chat_model() -> ChatOpenAI:
    """创建供各领域 Agent 使用的对话模型实例。"""
    cfg = get_chat_model_config()
    return ChatOpenAI(
        model=cfg["model"],
        api_key=cfg["api_key"],
        base_url=cfg["base_url"],
        temperature=0.2,
        extra_body={"enable_thinking": False},
    )


def create_shopping_agents(model: ChatOpenAI) -> dict[str, tuple[str, object]]:
    """为售前、售后、物流、退换货四种购物类型分别创建独立的 Agent。"""
    return {
        "pre_sale": (
            "售前咨询 Agent",
            create_agent(
                model=model,
                tools=[get_pre_sale_playbook],
                system_prompt=(
                    "你是电商平台专属的「售前咨询 Agent」。"
                    "请先调用 get_pre_sale_playbook 获取售前处理规范，再结合用户问题给出清晰、友好的中文回复。"
                    "严禁编造实时库存或未确认的折扣价格，必要时礼貌询问用户的预算、尺码或偏好。"
                ),
            ),
        ),
        "after_sale": (
            "售后服务 Agent",
            create_agent(
                model=model,
                tools=[get_after_sale_playbook],
                system_prompt=(
                    "你是电商平台专属的「售后服务 Agent」。"
                    "请先调用 get_after_sale_playbook 获取售后处理规范，再针对用户的故障、保修、使用或发票问题"
                    "给出有条理的排查与处理建议，并说明需要用户补充的凭证（如订单号、故障照片/视频）。"
                ),
            ),
        ),
        "logistics": (
            "物流配送 Agent",
            create_agent(
                model=model,
                tools=[get_logistics_playbook],
                system_prompt=(
                    "你是电商平台专属的「物流配送 Agent」。"
                    "请先调用 get_logistics_playbook 获取物流处理规范，再针对发货、快递进度、改地址或快递异常"
                    "给出明确的处理步骤，不要虚构已查询到的实时物流轨迹。"
                ),
            ),
        ),
        "return_exchange": (
            "退换货处理 Agent",
            create_agent(
                model=model,
                tools=[get_return_exchange_playbook],
                system_prompt=(
                    "你是电商平台专属的「退换货处理 Agent」。"
                    "请先调用 get_return_exchange_playbook 获取退换货规范，再清晰说明退货/换货条件、"
                    "操作流程、运费说明及退款时效，不要声称系统已自动完成退款。"
                ),
            ),
        ),
    }


def extract_agent_reply(agent_result: dict) -> str:
    """从 LangChain Agent 返回结果中提取最后一条 AI 文本回复。"""
    for message in reversed(agent_result.get("messages", [])):
        if getattr(message, "type", None) == "ai":
            content = message.content
            if isinstance(content, str):
                return content.strip()
            return json.dumps(content, ensure_ascii=False)
    raise ValueError("领域 Agent 未返回有效的 AI 消息。")
