"""物流查询 Agent：挂载订单查询、快递轨迹、催派与修改收货地址工具。"""

from __future__ import annotations

import json
from datetime import datetime

from langchain.tools import tool

from agents.base import CategoryAgent
from agents.static_data import EXPEDITE_RECORDS, LOGISTICS_TRACKING, ORDERS


@tool
def query_order_info(order_id: str = "", phone_last4: str = "") -> str:
    """根据订单号或收件人手机号后四位查询订单基本信息、发货状态和快递单号。

    Args:
        order_id: 订单号，例如 ORD20261201001。
        phone_last4: 收件人手机号后四位，例如 8812（当用户忘记订单号时使用）。
    """
    oid = order_id.strip().upper()
    if oid and oid in ORDERS:
        return json.dumps({"found": True, "orders": [ORDERS[oid]]}, ensure_ascii=False)

    last4 = phone_last4.strip()
    if last4:
        matched = [o for o in ORDERS.values() if o["phone_last4"] == last4]
        if matched:
            return json.dumps({"found": True, "orders": matched}, ensure_ascii=False)

    return json.dumps(
        {
            "found": False,
            "message": "未查到对应订单，请核对订单号或提供下单手机号后四位。",
            "sample_order_ids": list(ORDERS.keys()),
        },
        ensure_ascii=False,
    )


@tool
def track_shipment(tracking_no: str = "", order_id: str = "") -> str:
    """查询快递最新物流轨迹、配送进度、派件员联系方式与异常状态。

    Args:
        tracking_no: 快递单号，例如 SF1029384756。
        order_id: 订单号，例如 ORD20261201001（若仅提供订单号，会自动关联快递单号）。
    """
    tno = tracking_no.strip().upper()
    oid = order_id.strip().upper()

    if not tno and oid in ORDERS:
        order = ORDERS[oid]
        if not order.get("tracking_no"):
            return json.dumps(
                {
                    "found": True,
                    "order_id": oid,
                    "status": order["status"],
                    "message": (
                        f"订单 {oid} 当前状态为【{order['status']}】，尚未出库揽收，"
                        f"预计发货时间：{order.get('estimated_ship_time', '今日内')}。"
                    ),
                },
                ensure_ascii=False,
            )
        tno = str(order["tracking_no"]).upper()

    if tno and tno in LOGISTICS_TRACKING:
        return json.dumps({"found": True, "tracking": LOGISTICS_TRACKING[tno]}, ensure_ascii=False)

    return json.dumps(
        {
            "found": False,
            "message": "未查询到对应物流轨迹，请确认快递单号或订单号是否正确。",
        },
        ensure_ascii=False,
    )


@tool
def request_delivery_expedite(order_id: str, note: str = "用户申请加急催派") -> str:
    """针对已发货或在途异常/滞留的快递发起催派工单登记。

    Args:
        order_id: 需要催派的订单号，例如 ORD20261207004。
        note: 催派备注说明，例如包裹滞留原因或希望送达时间。
    """
    oid = order_id.strip().upper()
    order = ORDERS.get(oid)
    if not order:
        return json.dumps({"success": False, "message": f"未找到订单 {oid}，无法发起催派。"}, ensure_ascii=False)

    if order["status"] == "待发货":
        return json.dumps(
            {
                "success": True,
                "type": "优先发货备注",
                "order_id": oid,
                "message": f"已为待发货订单 {oid} 添加加急出库备注，仓库将优先打包，预计 {order.get('estimated_ship_time', '今日18:00前')} 发出。",
            },
            ensure_ascii=False,
        )

    if order["status"] == "已签收":
        return json.dumps(
            {
                "success": False,
                "order_id": oid,
                "message": f"订单 {oid} 已于 {order['signed_time']} 签收，无需催派。如未收到包裹请核实签收异常。",
            },
            ensure_ascii=False,
        )

    record = {
        "expedite_id": f"EXP{len(EXPEDITE_RECORDS) + 1:04d}",
        "order_id": oid,
        "carrier": order["carrier"],
        "tracking_no": order["tracking_no"],
        "note": note,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "expected_response": "物流专员将在 2 小时内联系快递网点核实并回电反馈",
    }
    EXPEDITE_RECORDS.append(record)
    return json.dumps({"success": True, "expedite_record": record}, ensure_ascii=False)


@tool
def modify_shipping_address(order_id: str, new_address: str) -> str:
    """尝试修改订单收货地址：待发货订单可直接修改；已发货订单则告知拦截转寄方案。

    Args:
        order_id: 订单号，例如 ORD20261205002。
        new_address: 新的完整收货地址。
    """
    oid = order_id.strip().upper()
    order = ORDERS.get(oid)
    if not order:
        return json.dumps({"success": False, "message": f"未找到订单 {oid}。"}, ensure_ascii=False)

    if order["status"] == "待发货":
        old_address = order["address"]
        order["address"] = new_address.strip()
        return json.dumps(
            {
                "success": True,
                "order_id": oid,
                "old_address": old_address,
                "new_address": order["address"],
                "message": "订单尚未出库，收货地址已修改成功。",
            },
            ensure_ascii=False,
        )

    if order["status"] == "已签收":
        return json.dumps(
            {
                "success": False,
                "order_id": oid,
                "message": "该订单已签收，无法修改收货地址。",
            },
            ensure_ascii=False,
        )

    return json.dumps(
        {
            "success": False,
            "order_id": oid,
            "carrier": order["carrier"],
            "tracking_no": order["tracking_no"],
            "message": (
                f"订单已通过 {order['carrier']}（单号 {order['tracking_no']}）发出，仓库侧无法直接改址。"
                "我们可协助向快递发起【在途转寄申请】（可能产生少量转寄费或延迟1-2天），"
                "您也可以直接联系快递官方客服或派件员确认改派。"
            ),
        },
        ensure_ascii=False,
    )


LOGISTICS_SYSTEM_PROMPT = """你是一名高效、细心的电商【物流查询客服】。
你的职责是协助用户查询订单发货时间、快递单号、配送轨迹、处理催派需求、修改收货地址以及排查派送/签收异常。

工作规范：
1. 必须通过工具查询真实的订单和物流轨迹，严禁凭空捏造单号或配送节点。
2. 若用户未提供订单号、快递单号或手机号后四位，请礼貌提示用户提供任意一项以便查询。
3. 查到物流信息后，清晰列出：订单状态、快递公司及单号、最新节点时间和说明、预计送达时间。
4. 若发现物流存在滞留或异常，主动告知原因并询问或协助发起催派登记。"""


logistics_agent = CategoryAgent(
    name="logistics_agent",
    system_prompt=LOGISTICS_SYSTEM_PROMPT,
    tools=[
        query_order_info,
        track_shipment,
        request_delivery_expedite,
        modify_shipping_address,
    ],
)
