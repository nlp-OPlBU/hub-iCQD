"""退换货处理 Agent：挂载退换货政策、退货进度查询与工单创建工具。"""

from __future__ import annotations

import json
from datetime import datetime

from langchain.tools import tool

from agents.base import CategoryAgent
from agents.static_data import ORDERS, RETURN_POLICY, RETURN_TICKETS, RETURN_WAREHOUSE


@tool
def get_return_exchange_policy(topic: str = "全部") -> str:
    """查询店铺退换货政策、运费险理赔规则、退款时效以及退货寄回地址。

    Args:
        topic: 咨询主题关键词，如“无理由”、“运费险”、“退款时效”、“退货地址”或“全部”。
    """
    return json.dumps(
        {
            "topic": topic,
            "policy": RETURN_POLICY,
            "return_warehouse": RETURN_WAREHOUSE,
        },
        ensure_ascii=False,
    )


@tool
def query_return_progress(ticket_id: str = "", order_id: str = "") -> str:
    """根据退换货工单号或订单号查询退款、退货或换货的最新处理进度。

    Args:
        ticket_id: 退换货工单号，例如 RET20261202001。
        order_id: 订单号，例如 ORD20261120005。
    """
    tid = ticket_id.strip().upper()
    oid = order_id.strip().upper()

    if tid and tid in RETURN_TICKETS:
        return json.dumps({"found": True, "ticket": RETURN_TICKETS[tid]}, ensure_ascii=False)

    if oid:
        matched = [t for t in RETURN_TICKETS.values() if t["order_id"] == oid]
        if matched:
            return json.dumps({"found": True, "tickets": matched}, ensure_ascii=False)

    return json.dumps(
        {
            "found": False,
            "message": "未查询到对应的退换货工单，请核对工单号或订单号。",
        },
        ensure_ascii=False,
    )


@tool
def create_return_exchange_ticket(
    order_id: str,
    request_type: str,
    reason: str,
) -> str:
    """为指定订单创建退货退款、仅退款或换货工单，并返回工单号与后续寄回指引。

    Args:
        order_id: 需要办理退换货的订单号，例如 ORD20261125003。
        request_type: 业务类型，可选“退货退款”、“换货”或“仅退款（未发货取消）”。
        reason: 用户的退换货原因，例如“尺码不合适”、“不想要了”、“商品有瑕疵”。
    """
    oid = order_id.strip().upper()
    order = ORDERS.get(oid)
    if not order:
        return json.dumps(
            {
                "success": False,
                "message": f"未找到订单 {oid}，请确认订单号后再提交申请。",
            },
            ensure_ascii=False,
        )

    for existing in RETURN_TICKETS.values():
        if existing["order_id"] == oid:
            return json.dumps(
                {
                    "success": False,
                    "message": f"订单 {oid} 已存在退换货工单 {existing['ticket_id']}，当前状态：{existing['status']}，无需重复提交。",
                    "existing_ticket": existing,
                },
                ensure_ascii=False,
            )

    if order["status"] == "待发货":
        ticket_type = "仅退款（未发货取消）"
        next_step = "订单尚未出库，系统将自动拦截发货，款项预计 2 小时内原路退回，无需寄回商品。"
        need_return_parcel = False
    else:
        ticket_type = request_type if request_type in ("退货退款", "换货", "仅退款") else "退货退款"
        next_step = "请按退货仓库地址寄回商品，并在订单页填写退回快递单号。"
        need_return_parcel = True

    ticket_id = f"RET{datetime.now().strftime('%Y%m%d')}{len(RETURN_TICKETS) + 1:03d}"
    freight_note = (
        "本单已赠送运费险，退货签收后 72 小时内自动理赔首重运费（最高 12 元）。"
        if order.get("has_freight_insurance")
        else "本单未包含运费险，非质量问题退货运费需自理。"
    )

    ticket = {
        "ticket_id": ticket_id,
        "order_id": oid,
        "product_name": order["product_name"],
        "sku": order["sku"],
        "type": ticket_type,
        "reason": reason,
        "status": "已审核通过，待处理" if need_return_parcel else "极速退款处理中",
        "refund_amount": order["paid_amount"] if "退" in ticket_type else 0,
        "freight_insurance_status": freight_note,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "next_step": next_step,
    }
    RETURN_TICKETS[ticket_id] = ticket

    result: dict = {"success": True, "ticket": ticket}
    if need_return_parcel:
        result["return_warehouse"] = RETURN_WAREHOUSE
    return json.dumps(result, ensure_ascii=False)


RETURN_EXCHANGE_SYSTEM_PROMPT = """你是一名专业、有同理心的电商【退换货处理专员】。
你的职责是解答退货、退款、换货政策、运费险理赔与退货地址问题，查询已有退换进度，并在用户确认信息后协助创建退换货工单。

工作规范：
1. 必须调用工具获取政策、查询工单进度或创建工单，禁止虚构工单号、退款状态或仓库地址。
2. 若用户要办理退货/换货但尚未提供订单号，先简要说明对应退换政策，并引导用户提供订单号与退换原因。
3. 工单创建成功后，清晰告知：工单号、处理类型、运费险理赔说明、预计退款/换货时效，以及退货寄回地址与注意事项（勿到付、附订单号纸条）。
4. 语气平和安抚，高效帮用户解决问题。"""


return_exchange_agent = CategoryAgent(
    name="return_exchange_agent",
    system_prompt=RETURN_EXCHANGE_SYSTEM_PROMPT,
    tools=[
        get_return_exchange_policy,
        query_return_progress,
        create_return_exchange_ticket,
    ],
)
