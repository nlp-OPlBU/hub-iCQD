"""工具层：确定性查询与写入，所有事实（价格、单号、时效）都从这里出。

每个工具返回 dict，失败时返回 {"ok": false, "error": "..."}，
让 Agent 能把「查不到」如实告诉用户，而不是编造。
"""

from __future__ import annotations

import hashlib
import json
from datetime import date
from typing import Any, Callable

from . import store

ToolFn = Callable[..., dict[str, Any]]


def _ok(**payload: Any) -> dict[str, Any]:
    return {"ok": True, **payload}


def _err(message: str) -> dict[str, Any]:
    return {"ok": False, "error": message}


def _order_days_since(order: dict[str, Any], field: str) -> int | None:
    raw = order.get(field)
    if not raw:
        return None
    try:
        return (date.today() - date.fromisoformat(raw)).days
    except ValueError:
        return None


# ---------------- 售前 ----------------

def search_products(
    keyword: str = "",
    category: str = "",
    max_price: float | None = None,
    in_stock_only: bool = False,
    limit: int = 5,
) -> dict[str, Any]:
    keyword = (keyword or "").strip().lower()
    category = (category or "").strip()
    hits: list[dict[str, Any]] = []

    for product in store.products().values():
        haystack = " ".join(
            [
                product["name"],
                product["category"],
                " ".join(product.get("highlights", [])),
                " ".join(product.get("specs", {}).keys()),
                " ".join(str(v) for v in product.get("specs", {}).values()),
            ]
        ).lower()
        if keyword and keyword not in haystack:
            continue
        if category and category not in product["category"]:
            continue
        if max_price is not None and product["price"] > max_price:
            continue
        if in_stock_only and product["stock"] <= 0:
            continue
        hits.append(
            {
                "product_id": product["product_id"],
                "name": product["name"],
                "category": product["category"],
                "price": product["price"],
                "stock": product["stock"],
                "highlights": product.get("highlights", []),
            }
        )

    hits.sort(key=lambda item: (item["stock"] <= 0, item["price"]))
    return _ok(total=len(hits), products=hits[: max(1, min(limit, 10))])


def get_product(product_id: str) -> dict[str, Any]:
    product = store.products().get((product_id or "").strip().upper())
    if not product:
        return _err(f"没有找到商品 {product_id}，可先用 search_products 查商品编号")
    return _ok(product=product)


def get_promotions(product_id: str = "") -> dict[str, Any]:
    pid = (product_id or "").strip().upper()
    items = [
        promo
        for promo in store.promotions()
        if not pid or pid in promo.get("scope", "") or "全场" in promo.get("scope", "")
    ]
    return _ok(total=len(items), promotions=items)


# ---------------- 售后 ----------------

def get_order(order_id: str) -> dict[str, Any]:
    order = store.orders().get((order_id or "").strip().upper())
    if not order:
        return _err(
            f"没有找到订单 {order_id}，请核对订单号；"
            f"当前可查订单：{'、'.join(store.orders().keys())}"
        )
    product = store.products().get(order["product_id"], {})
    days = _order_days_since(order, "delivered_at")
    return _ok(
        order={
            **order,
            "product_name": product.get("name", ""),
            "delivered_days": days,
        }
    )


def get_warranty(product_id: str = "") -> dict[str, Any]:
    product = store.products().get((product_id or "").strip().upper())
    return _ok(
        product_id=product["product_id"] if product else product_id,
        product_warranty=product.get("warranty", "") if product else "",
        rules=store.policies().get("warranty", []),
    )


def create_ticket(
    order_id: str, issue: str, contact: str = ""
) -> dict[str, Any]:
    order = store.orders().get((order_id or "").strip().upper())
    if not order:
        return _err(f"没有找到订单 {order_id}，无法创建售后工单")
    if not (issue or "").strip():
        return _err("需要先描述具体问题，才能创建工单")
    digest = hashlib.sha1(f"{order_id}|{issue}".encode("utf-8")).hexdigest()[:6].upper()
    return _ok(
        ticket_id=f"TK{digest}",
        order_id=order["order_id"],
        issue=issue.strip(),
        contact=contact or "订单绑定手机号",
        status="已受理，售后专员 24 小时内联系",
    )


# ---------------- 物流 ----------------

def track_shipment(tracking_no: str = "", order_id: str = "") -> dict[str, Any]:
    tracking = (tracking_no or "").strip().upper()
    if not tracking and order_id:
        order = store.orders().get(order_id.strip().upper())
        if not order:
            return _err(f"没有找到订单 {order_id}")
        tracking = (order.get("tracking_no") or "").strip().upper()
        if not tracking:
            return _ok(
                order_id=order["order_id"],
                status=order["status"],
                message="该订单尚未发货，暂无运单号",
            )
    shipment = store.shipments().get(tracking)
    if not shipment:
        return _err(f"没有查到运单 {tracking} 的轨迹")
    return _ok(shipment=shipment)


def update_address(order_id: str, new_address: str) -> dict[str, Any]:
    order = store.orders().get((order_id or "").strip().upper())
    if not order:
        return _err(f"没有找到订单 {order_id}")
    if order["status"] != "pending_shipment":
        return _err(
            f"订单当前状态为 {order['status']}，已发货订单无法直接改地址，"
            "需联系承运商中转"
        )
    if not (new_address or "").strip():
        return _err("新地址不能为空")
    return _ok(
        order_id=order["order_id"],
        previous_address=order["address"],
        new_address=new_address.strip(),
        status="已提交修改，仓库发货前生效",
    )


# ---------------- 退换货 ----------------

_QUALITY_WORDS = ("质量", "坏", "故障", "破损", "异味", "裂", "失灵", "不工作", "无法")
_UNOPENED_WORDS = ("未拆封", "没拆", "未开封", "没开封")
_EXCEPTION_CATEGORIES = ("耳机", "键盘")


def check_return_eligibility(order_id: str, reason: str = "") -> dict[str, Any]:
    order = store.orders().get((order_id or "").strip().upper())
    if not order:
        return _err(f"没有找到订单 {order_id}")

    if order["status"] == "cancelled":
        return _ok(
            eligible=False,
            order_id=order["order_id"],
            rule="R4",
            reason="订单已取消，退款正在原路退回，无需再申请退货",
        )
    if order["status"] != "delivered":
        return _ok(
            eligible=False,
            order_id=order["order_id"],
            rule="R1",
            reason=f"订单状态为 {order['status']}，需签收后才能申请退换货",
        )

    days = _order_days_since(order, "delivered_at") or 0
    reason_text = (reason or "").strip()
    is_quality = any(word in reason_text for word in _QUALITY_WORDS)
    unopened = any(word in reason_text for word in _UNOPENED_WORDS)
    product = store.products().get(order["product_id"], {})
    category = product.get("category", "")

    if is_quality:
        if days <= 15:
            return _ok(
                eligible=True,
                order_id=order["order_id"],
                rule="R2",
                reason=f"签收 {days} 天，处于 15 天质量问题退换窗口内，运费由商家承担",
                suggested_action="create_return",
            )
        return _ok(
            eligible=False,
            order_id=order["order_id"],
            rule="R2",
            reason=f"签收 {days} 天，已超过 15 天质量问题退换窗口，可申请付费维修",
        )

    if days > 7:
        return _ok(
            eligible=False,
            order_id=order["order_id"],
            rule="R1",
            reason=f"签收 {days} 天，已超过七天无理由窗口",
        )

    if category in _EXCEPTION_CATEGORIES and not unopened:
        return _ok(
            eligible=False,
            order_id=order["order_id"],
            rule="R3",
            reason=(
                f"{category}类商品拆封后影响二次销售，不支持七天无理由；"
                "若存在质量问题可按 R2 申请退换"
            ),
        )

    return _ok(
        eligible=True,
        order_id=order["order_id"],
        rule="R1",
        reason=f"签收 {days} 天，在七天无理由窗口内，退货运费由买家承担",
        suggested_action="create_return",
    )


def create_return(order_id: str, reason: str, quantity: int = 1) -> dict[str, Any]:
    eligibility = check_return_eligibility(order_id, reason)
    if not eligibility.get("ok"):
        return eligibility
    if not eligibility.get("eligible"):
        return _err(f"暂不满足退货条件：{eligibility['reason']}")
    order = store.orders()[order_id.strip().upper()]
    digest = hashlib.sha1(f"{order_id}|{reason}".encode("utf-8")).hexdigest()[:6].upper()
    return _ok(
        return_id=f"RT{digest}",
        order_id=order["order_id"],
        quantity=max(1, int(quantity or 1)),
        reason=reason.strip(),
        rule=eligibility["rule"],
        status="申请已提交，等待仓库审核（1 个工作日内）",
        next_step="审核通过后按短信提示寄回商品，仓库签收后 1-3 个工作日退款",
    )


def get_return_policy(topic: str = "") -> dict[str, Any]:
    policies = store.policies()
    keyword = (topic or "").strip()
    sections = policies.get("returns", [])
    if keyword:
        matched = [
            item
            for item in sections
            if keyword in item["title"] or keyword in item["content"]
        ]
        if matched:
            sections = matched
    return _ok(version=policies.get("version"), sections=sections)


# ---------------- 优惠促销 ----------------

DEMO_USER = "u_1001"


def quote_price(product_id: str, quantity: int = 1) -> dict[str, Any]:
    """按当前活动计算实付价，避免模型自己心算出错。"""

    product = store.products().get((product_id or "").strip().upper())
    if not product:
        return _err(f"没有找到商品 {product_id}，请先确认商品编号")

    qty = max(1, int(quantity or 1))
    subtotal = round(product["price"] * qty, 2)
    options: list[dict[str, Any]] = []

    for promo in store.promotions():
        scope = promo.get("scope", "")
        pid = product["product_id"]
        if pid not in scope and "全场" not in scope:
            continue
        discount = promo.get("discount") or {}
        kind = discount.get("type")
        if kind == "threshold":
            if subtotal < discount.get("threshold", 0):
                continue
            saving = float(discount.get("off", 0))
        elif kind == "percent":
            saving = round(subtotal * (100 - float(discount.get("percent", 100))) / 100, 2)
        elif kind == "trade_in":
            saving = float(discount.get("off", 0))
        else:
            continue
        options.append(
            {
                "promotion_id": promo["promotion_id"],
                "name": promo["name"],
                "saving": saving,
                "payable": round(subtotal - saving, 2),
                "stackable": promo.get("stackable", False),
                "rule": promo["rule"],
                "extra_requirement": "需先完成旧机回收估价" if kind == "trade_in" else "",
            }
        )

    options.sort(key=lambda item: -item["saving"])
    return _ok(
        product_id=product["product_id"],
        quantity=qty,
        unit_price=product["price"],
        subtotal=subtotal,
        best=options[0] if options else None,
        options=options,
        note="价格由 quote_price 计算，模型不要自行加减；叠加规则以 rule 字段为准",
    )


def get_coupons(user_id: str = DEMO_USER) -> dict[str, Any]:
    account = store.accounts().get((user_id or DEMO_USER).strip())
    if not account:
        return _err(f"没有找到用户 {user_id}")
    return _ok(user_id=account["user_id"], total=len(account["coupons"]), coupons=account["coupons"])


# ---------------- 支付与发票 ----------------

def get_payments(order_id: str = "") -> dict[str, Any]:
    records = store.payments()
    order_key = (order_id or "").strip().upper()
    if order_key:
        records = [item for item in records if item["order_id"] == order_key]
    if not records:
        return _err(
            f"没有找到订单 {order_key} 的支付流水" if order_key else "没有支付流水"
        )
    total = round(sum(float(item["amount"]) for item in records), 2)
    return _ok(
        order_id=order_key or None,
        total_amount=total,
        count=len(records),
        records=records,
        hint="同一订单出现两条金额相同的成功流水时，说明疑似重复扣款",
    )


def request_invoice(
    order_id: str,
    invoice_type: str = "电子普通发票",
    title: str = "个人",
    tax_no: str = "",
) -> dict[str, Any]:
    order = store.orders().get((order_id or "").strip().upper())
    if not order:
        return _err(f"没有找到订单 {order_id}")

    records = [item for item in store.payments() if item["order_id"] == order["order_id"]]
    if not records:
        return _err("该订单没有支付记录，无法开票")
    if any(item.get("invoice_status") == "已开票" for item in records):
        return _err(f"订单 {order['order_id']} 已开过发票，如需换开请提供原发票信息")

    if "专用" in invoice_type and not (tax_no or "").strip():
        return _err("增值税专用发票需要提供公司名称与税号（tax_no）")
    if "专用" in invoice_type and (title or "").strip() in {"", "个人"}:
        return _err("专用发票抬头必须是公司名称")

    digest = hashlib.sha1(
        f"{order['order_id']}|{invoice_type}|{title}".encode("utf-8")
    ).hexdigest()[:6].upper()
    return _ok(
        invoice_id=f"IV{digest}",
        order_id=order["order_id"],
        invoice_type=invoice_type,
        title=title,
        tax_no=tax_no or None,
        amount=order["amount"],
        status="开票申请已提交，3 个工作日内发送至订单绑定邮箱",
        rule="S3",
    )


# ---------------- 账户与会员 ----------------

def get_account(user_id: str = DEMO_USER) -> dict[str, Any]:
    account = store.accounts().get((user_id or DEMO_USER).strip())
    if not account:
        return _err(f"没有找到用户 {user_id}")
    return _ok(account=account)


def list_addresses(user_id: str = DEMO_USER) -> dict[str, Any]:
    account = store.accounts().get((user_id or DEMO_USER).strip())
    if not account:
        return _err(f"没有找到用户 {user_id}")
    return _ok(user_id=account["user_id"], addresses=account["addresses"])


# ---------------- 投诉建议 ----------------

def get_service_policy(topic: str = "") -> dict[str, Any]:
    sections = store.policies().get("service", [])
    keyword = (topic or "").strip()
    if keyword:
        sections = [
            item for item in sections
            if keyword in item["title"] or keyword in item["content"]
        ] or sections
    return _ok(sections=sections)


def create_complaint(
    detail: str, order_id: str = "", contact: str = ""
) -> dict[str, Any]:
    if not (detail or "").strip():
        return _err("请先说明投诉或建议的具体内容")
    order_key = (order_id or "").strip().upper()
    if order_key and order_key not in store.orders():
        return _err(f"没有找到订单 {order_key}，可不填订单号直接提交投诉")
    digest = hashlib.sha1(f"{detail}|{order_key}".encode("utf-8")).hexdigest()[:6].upper()
    return _ok(
        complaint_id=f"CP{digest}",
        order_id=order_key or None,
        detail=detail.strip(),
        contact=contact or "账户绑定手机号",
        status="已受理",
        sla="24 小时内首次响应，48 小时内给出处理方案（S1）",
    )


# ---------------- 注册表 ----------------

SCHEMAS: dict[str, dict[str, Any]] = {
    "search_products": {
        "type": "function",
        "function": {
            "name": "search_products",
            "description": "按关键词/品类/预算检索商品，返回价格、库存与卖点",
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {"type": "string", "description": "关键词，如 键盘、降噪"},
                    "category": {"type": "string", "description": "品类，如 键盘、耳机"},
                    "max_price": {"type": "number", "description": "预算上限（元）"},
                    "in_stock_only": {"type": "boolean", "description": "只看有货"},
                    "limit": {"type": "integer", "description": "返回条数，默认 5"},
                },
            },
        },
    },
    "get_product": {
        "type": "function",
        "function": {
            "name": "get_product",
            "description": "查询单个商品的完整参数、库存与保修",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id": {"type": "string", "description": "商品编号，如 P1001"}
                },
                "required": ["product_id"],
            },
        },
    },
    "get_promotions": {
        "type": "function",
        "function": {
            "name": "get_promotions",
            "description": "查询当前优惠活动与叠加规则",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id": {"type": "string", "description": "可选，限定商品编号"}
                },
            },
        },
    },
    "get_order": {
        "type": "function",
        "function": {
            "name": "get_order",
            "description": "按订单号查询订单状态、金额、收货信息与运单号",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string", "description": "订单号，如 O2026112800001"}
                },
                "required": ["order_id"],
            },
        },
    },
    "get_warranty": {
        "type": "function",
        "function": {
            "name": "get_warranty",
            "description": "查询商品的保修政策与保修范围",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id": {"type": "string", "description": "商品编号，可选"}
                },
            },
        },
    },
    "create_ticket": {
        "type": "function",
        "function": {
            "name": "create_ticket",
            "description": "为已购商品创建售后工单（故障、安装、投诉）",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string"},
                    "issue": {"type": "string", "description": "问题描述"},
                    "contact": {"type": "string", "description": "联系方式，可选"},
                },
                "required": ["order_id", "issue"],
            },
        },
    },
    "track_shipment": {
        "type": "function",
        "function": {
            "name": "track_shipment",
            "description": "查询运单轨迹；只给订单号也可自动找到运单",
            "parameters": {
                "type": "object",
                "properties": {
                    "tracking_no": {"type": "string"},
                    "order_id": {"type": "string"},
                },
            },
        },
    },
    "update_address": {
        "type": "function",
        "function": {
            "name": "update_address",
            "description": "修改未发货订单的收货地址",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string"},
                    "new_address": {"type": "string"},
                },
                "required": ["order_id", "new_address"],
            },
        },
    },
    "check_return_eligibility": {
        "type": "function",
        "function": {
            "name": "check_return_eligibility",
            "description": "校验订单是否满足退换货条件，返回命中的政策条款",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string"},
                    "reason": {"type": "string", "description": "退货原因，用于判断质量/无理由"},
                },
                "required": ["order_id"],
            },
        },
    },
    "create_return": {
        "type": "function",
        "function": {
            "name": "create_return",
            "description": "发起退货申请（内部会再做一次资格校验）",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string"},
                    "reason": {"type": "string"},
                    "quantity": {"type": "integer"},
                },
                "required": ["order_id", "reason"],
            },
        },
    },
    "get_return_policy": {
        "type": "function",
        "function": {
            "name": "get_return_policy",
            "description": "查询退换货政策条款原文，回答政策类问题",
            "parameters": {
                "type": "object",
                "properties": {
                    "topic": {"type": "string", "description": "主题词，如 无理由、价保、退款"}
                },
            },
        },
    },
    "quote_price": {
        "type": "function",
        "function": {
            "name": "quote_price",
            "description": "按当前活动计算商品实付价，返回最优方案与全部可选方案",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id": {"type": "string", "description": "商品编号，如 P1001"},
                    "quantity": {"type": "integer", "description": "数量，默认 1"},
                },
                "required": ["product_id"],
            },
        },
    },
    "get_coupons": {
        "type": "function",
        "function": {
            "name": "get_coupons",
            "description": "查询用户已领取的优惠券及使用规则",
            "parameters": {
                "type": "object",
                "properties": {
                    "user_id": {"type": "string", "description": "用户编号，默认演示用户 u_1001"}
                },
            },
        },
    },
    "get_payments": {
        "type": "function",
        "function": {
            "name": "get_payments",
            "description": "查询订单支付流水，用于排查扣款异常与开票状态",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string", "description": "订单号，留空则返回全部流水"}
                },
            },
        },
    },
    "request_invoice": {
        "type": "function",
        "function": {
            "name": "request_invoice",
            "description": "为已支付订单申请发票；专用发票必须提供公司名称与税号",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string"},
                    "invoice_type": {
                        "type": "string",
                        "description": "电子普通发票 或 增值税专用发票",
                    },
                    "title": {"type": "string", "description": "发票抬头，个人或公司名称"},
                    "tax_no": {"type": "string", "description": "税号，专票必填"},
                },
                "required": ["order_id"],
            },
        },
    },
    "get_account": {
        "type": "function",
        "function": {
            "name": "get_account",
            "description": "查询会员等级、成长值、积分、登录状态与脱敏手机号",
            "parameters": {
                "type": "object",
                "properties": {
                    "user_id": {"type": "string", "description": "用户编号，默认演示用户 u_1001"}
                },
            },
        },
    },
    "list_addresses": {
        "type": "function",
        "function": {
            "name": "list_addresses",
            "description": "查询用户收货地址簿",
            "parameters": {
                "type": "object",
                "properties": {
                    "user_id": {"type": "string", "description": "用户编号，默认演示用户 u_1001"}
                },
            },
        },
    },
    "get_service_policy": {
        "type": "function",
        "function": {
            "name": "get_service_policy",
            "description": "查询投诉时效、客服时间、开票规则、重复扣款处理等服务政策",
            "parameters": {
                "type": "object",
                "properties": {
                    "topic": {"type": "string", "description": "主题词，如 投诉、发票、扣款"}
                },
            },
        },
    },
    "create_complaint": {
        "type": "function",
        "function": {
            "name": "create_complaint",
            "description": "提交投诉或建议，返回投诉单号与处理时效",
            "parameters": {
                "type": "object",
                "properties": {
                    "detail": {"type": "string", "description": "投诉或建议的具体内容"},
                    "order_id": {"type": "string", "description": "关联订单号，可选"},
                    "contact": {"type": "string", "description": "联系方式，可选"},
                },
                "required": ["detail"],
            },
        },
    },
}

FUNCTIONS: dict[str, ToolFn] = {
    "search_products": search_products,
    "get_product": get_product,
    "get_promotions": get_promotions,
    "get_order": get_order,
    "get_warranty": get_warranty,
    "create_ticket": create_ticket,
    "track_shipment": track_shipment,
    "update_address": update_address,
    "check_return_eligibility": check_return_eligibility,
    "create_return": create_return,
    "get_return_policy": get_return_policy,
    "quote_price": quote_price,
    "get_coupons": get_coupons,
    "get_payments": get_payments,
    "request_invoice": request_invoice,
    "get_account": get_account,
    "list_addresses": list_addresses,
    "get_service_policy": get_service_policy,
    "create_complaint": create_complaint,
}


class ToolRegistry:
    """按 Agent 白名单裁剪工具集，避免跨类乱用。"""

    def __init__(self, names: tuple[str, ...]) -> None:
        self.names = names

    def schemas(self) -> list[dict[str, Any]]:
        return [SCHEMAS[name] for name in self.names if name in SCHEMAS]

    def call(self, name: str, arguments: str) -> dict[str, Any]:
        if name not in self.names or name not in FUNCTIONS:
            return _err(f"工具 {name} 不在当前 Agent 的可用范围内")
        try:
            args = json.loads(arguments) if arguments else {}
        except json.JSONDecodeError:
            return _err(f"工具参数不是合法 JSON：{arguments}")
        if not isinstance(args, dict):
            return _err("工具参数必须是对象")
        try:
            return FUNCTIONS[name](**args)
        except TypeError as exc:
            return _err(f"工具参数不匹配：{exc}")
        except Exception as exc:  # 工具内部异常不应该打断对话
            return _err(f"工具执行失败：{exc}")
