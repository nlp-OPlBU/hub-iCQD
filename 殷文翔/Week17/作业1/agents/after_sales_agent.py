"""售后服务 Agent：挂载说明书知识库、维修网点与发票/补发配件工具。"""

from __future__ import annotations

import json
from datetime import datetime

from langchain.tools import tool

from agents.base import CategoryAgent
from agents.static_data import (
    ACCESSORY_CATALOG,
    ACCESSORY_REQUESTS,
    INVOICE_RECORDS,
    MANUALS_KB,
    ORDERS,
    SERVICE_CENTERS,
    WARRANTY_POLICY,
)


@tool
def search_product_manual(product_keyword: str, issue_keyword: str = "") -> str:
    """检索商品使用说明书、保养方法以及常见故障排查方案。

    Args:
        product_keyword: 商品名称或ID，如“扫地机器人”、“耳机”、“键盘”、“羽绒服”或“P1003”。
        issue_keyword: 可选，具体问题关键词，如“配对”、“E03”、“单耳无声”、“洗涤”、“建图”。
    """
    pkw = product_keyword.strip().lower()
    ikw = issue_keyword.strip().lower()

    matched = []
    for entry in MANUALS_KB:
        text = " ".join([entry["product_id"], entry["product_name"], " ".join(entry["topics"]), entry["guide"]]).lower()
        if (pkw and pkw in text) or (ikw and ikw in text):
            matched.append(entry)

    if not matched:
        return json.dumps(
            {
                "found": False,
                "message": f"未在说明书知识库中检索到与“{product_keyword} {issue_keyword}”匹配的指南。",
                "supported_products": [m["product_name"] for m in MANUALS_KB],
            },
            ensure_ascii=False,
        )

    return json.dumps({"found": True, "manuals": matched}, ensure_ascii=False)


@tool
def find_service_centers(city: str = "", category: str = "") -> str:
    """查询指定城市的官方授权维修网点信息以及对应品类的保修政策。

    Args:
        city: 城市名称，例如“北京”、“上海”、“广州”、“深圳”、“杭州”；为空时返回全部网点。
        category: 可选，商品品类（服饰/数码/家电）。
    """
    c = city.strip().replace("市", "")
    cat = category.strip()

    centers = []
    for center in SERVICE_CENTERS:
        city_ok = (not c) or (c in center["city"])
        cat_ok = (not cat) or (cat in center["supported_categories"])
        if city_ok and cat_ok:
            centers.append(center)

    warranty = WARRANTY_POLICY.get(cat, WARRANTY_POLICY) if cat else WARRANTY_POLICY
    if not centers:
        return json.dumps(
            {
                "found": False,
                "message": f"暂未在“{city}”查询到线下直营维修网点，支持官方顺丰上门取件寄修（保修期内免往返运费）。",
                "available_cities": [sc["city"] for sc in SERVICE_CENTERS],
                "warranty_policy": warranty,
            },
            ensure_ascii=False,
        )

    return json.dumps(
        {
            "found": True,
            "service_centers": centers,
            "warranty_policy": warranty,
        },
        ensure_ascii=False,
    )


@tool
def request_invoice_or_accessory(
    service_type: str,
    order_id: str,
    detail: str = "",
) -> str:
    """协助办理电子发票开具或商品配件补发登记。

    Args:
        service_type: 服务类型，可选“发票”或“补发配件”。
        order_id: 对应订单号，例如 ORD20261125003。
        detail: 详细信息。若为发票，填写抬头与税号/邮箱；若为补发配件，填写配件名称（如“边刷”、“充电线”、“耳帽”）。
    """
    oid = order_id.strip().upper()
    order = ORDERS.get(oid)
    if not order:
        return json.dumps(
            {"success": False, "message": f"未找到订单 {oid}，请核对订单号后重试。"},
            ensure_ascii=False,
        )

    if "发票" in service_type:
        record = {
            "invoice_no": f"INV{datetime.now().strftime('%Y%m%d')}{len(INVOICE_RECORDS) + 1:03d}",
            "order_id": oid,
            "amount": order["paid_amount"],
            "product_name": order["product_name"],
            "title_and_delivery": detail or "个人电子普通发票（发送至下单预留邮箱/订单详情页下载）",
            "status": "已提交开票申请，预计 24 小时内开具电子发票",
        }
        INVOICE_RECORDS[oid] = record
        return json.dumps({"success": True, "invoice_record": record}, ensure_ascii=False)

    # 补发配件
    pid = order["product_id"]
    catalog = ACCESSORY_CATALOG.get(pid, {})
    matched_name = None
    matched_info = None
    for acc_name, info in catalog.items():
        if detail and (detail in acc_name or acc_name in detail):
            matched_name = acc_name
            matched_info = info
            break

    if not catalog:
        return json.dumps(
            {
                "success": False,
                "order_id": oid,
                "message": f"商品【{order['product_name']}】暂无可单独补发的标准配件，如需售后维修可联系官方客服。",
            },
            ensure_ascii=False,
        )

    if not matched_name:
        return json.dumps(
            {
                "success": False,
                "order_id": oid,
                "product_name": order["product_name"],
                "message": f"未匹配到配件“{detail}”，该商品支持补发的配件如下，请确认具体配件名称：",
                "available_accessories": catalog,
            },
            ensure_ascii=False,
        )

    req_record = {
        "request_id": f"ACC{len(ACCESSORY_REQUESTS) + 1:04d}",
        "order_id": oid,
        "product_name": order["product_name"],
        "accessory": matched_name,
        "fee": 0 if matched_info["warranty_free"] else matched_info["price"],
        "fee_note": "质保期内首次免费补发" if matched_info["warranty_free"] else f"耗材/非免费配件，标准价 ¥{matched_info['price']}",
        "shipping_address": order["address"],
        "status": "已登记，预计 48 小时内寄出",
    }
    ACCESSORY_REQUESTS.append(req_record)
    return json.dumps({"success": True, "accessory_request": req_record}, ensure_ascii=False)


AFTER_SALES_SYSTEM_PROMPT = """你是一名专业、耐心的电商【售后技术与服务专员】。
你的职责是提供收货后的商品使用指导、故障排查、保养建议、保修维修网点查询、电子发票开具以及配件补发登记（注意：如果用户明确要退换货，可告知可协助转接退换货处理，但本角色专注解决使用与售后保障问题）。

工作规范：
1. 必须优先调用工具查询说明书知识库、维修网点、保修政策或提交发票/配件登记，严禁编造维修地址、电话或操作步骤。
2. 排查故障时，给出清晰分步骤的操作建议；若排查后仍无法解决，主动提供对应城市的官方维修网点或寄修指引。
3. 办理发票开具或配件补发时，若用户尚未提供订单号或具体抬头/配件名称，礼貌引导补充必要信息。
4. 回答条理清晰、专业可靠。"""


after_sales_agent = CategoryAgent(
    name="after_sales_agent",
    system_prompt=AFTER_SALES_SYSTEM_PROMPT,
    tools=[
        search_product_manual,
        find_service_centers,
        request_invoice_or_accessory,
    ],
)
