"""售前咨询 Agent：挂载商品库、尺码库存、优惠券与活动规则工具。"""

from __future__ import annotations

import json
from typing import Optional

from langchain.tools import tool

from agents.base import CategoryAgent
from agents.static_data import COUPONS, PRODUCTS, PROMOTIONS


def _find_products(keyword: str) -> list[dict]:
    kw = keyword.strip().lower()
    if not kw or kw in ("全部", "所有", "推荐", "商品"):
        return PRODUCTS

    matched = []
    for item in PRODUCTS:
        haystack = " ".join(
            [
                item["product_id"],
                item["name"],
                item["category"],
                item["highlights"],
                " ".join(item["colors"]),
                " ".join(f"{k}{v}" for k, v in item["specs"].items()),
            ]
        ).lower()
        if kw in haystack or any(token in haystack for token in kw.split() if len(token) >= 1):
            matched.append(item)
    return matched


@tool
def search_products(keyword: str = "") -> str:
    """检索商品库中的商品信息（价格、规格参数、颜色、卖点、库存概况）。

    Args:
        keyword: 商品名称、商品ID（如 P1001）、品类（服饰/数码/家电）或关键词；为空时返回全部商品列表。
    """
    matched = _find_products(keyword)
    if not matched:
        return json.dumps(
            {
                "found": False,
                "message": f"未找到与“{keyword}”直接匹配的商品。",
                "available_products": [
                    {"product_id": p["product_id"], "name": p["name"], "price": p["price"]}
                    for p in PRODUCTS
                ],
            },
            ensure_ascii=False,
        )

    return json.dumps({"found": True, "products": matched}, ensure_ascii=False)


@tool
def check_inventory_and_size(
    product_keyword: str,
    height_cm: Optional[int] = None,
    weight_kg: Optional[int] = None,
) -> str:
    """查询指定商品的各尺码/规格库存，并在提供身高体重时给出服饰尺码推荐。

    Args:
        product_keyword: 商品名称或商品ID（例如“羽绒服”或“P1001”）。
        height_cm: 可选，用户身高（厘米），用于服饰尺码推荐。
        weight_kg: 可选，用户体重（公斤），用于服饰尺码推荐。
    """
    matched = _find_products(product_keyword)
    if not matched:
        return json.dumps(
            {"found": False, "message": f"未找到商品：{product_keyword}"},
            ensure_ascii=False,
        )

    product = matched[0]
    result: dict = {
        "found": True,
        "product_id": product["product_id"],
        "name": product["name"],
        "inventory": product["inventory"],
    }

    size_guide = product.get("size_guide") or []
    if size_guide:
        result["size_guide"] = size_guide
        if height_cm is not None or weight_kg is not None:
            recommended = None
            best_score = 10**9
            for row in size_guide:
                h_low, h_high = row["height_cm"]
                w_low, w_high = row["weight_kg"]
                h_mid = (h_low + h_high) / 2
                w_mid = (w_low + w_high) / 2
                score = 0.0
                if height_cm is not None:
                    score += abs(height_cm - h_mid) * 1.0
                if weight_kg is not None:
                    score += abs(weight_kg - w_mid) * 1.8
                if score < best_score:
                    best_score = score
                    recommended = row["size"]

            stock = product["inventory"].get(recommended, 0) if recommended else 0
            result["recommended_size"] = recommended
            result["recommended_size_stock"] = stock
            if stock == 0:
                in_stock_sizes = [s for s, cnt in product["inventory"].items() if cnt > 0]
                result["stock_note"] = (
                    f"推荐尺码 {recommended} 当前已售罄，目前有货尺码：{', '.join(in_stock_sizes)}。"
                )

    return json.dumps(result, ensure_ascii=False)


@tool
def get_coupons_and_promotions(
    category: str = "",
    order_amount: Optional[float] = None,
) -> str:
    """查询当前优惠券、店铺满减活动、下单指南，并在提供金额时试算最优券后价。

    Args:
        category: 可选，商品品类（服饰/数码/家电），用于过滤适用优惠券。
        order_amount: 可选，预计下单金额（元），用于自动计算可用优惠券与最低到手价。
    """
    filtered_coupons = []
    for coupon in COUPONS:
        if category and category not in coupon["applicable_categories"]:
            continue
        filtered_coupons.append(coupon)

    payload: dict = {
        "promotions": PROMOTIONS,
        "coupons": filtered_coupons or COUPONS,
    }

    if order_amount is not None:
        best_option = None
        for coupon in filtered_coupons or COUPONS:
            if order_amount < coupon["min_spend"]:
                continue
            if coupon.get("discount_rate"):
                saved = min(
                    round(order_amount * (1 - coupon["discount_rate"]), 2),
                    coupon.get("max_discount", order_amount),
                )
            else:
                saved = float(coupon["discount"])
            final_price = round(max(order_amount - saved, 0.0), 2)
            candidate = {
                "coupon_code": coupon["code"],
                "coupon_name": coupon["name"],
                "saved_amount": saved,
                "estimated_final_price": final_price,
            }
            if best_option is None or candidate["saved_amount"] > best_option["saved_amount"]:
                best_option = candidate

        payload["price_estimation"] = {
            "original_amount": order_amount,
            "best_coupon": best_option,
        }

    return json.dumps(payload, ensure_ascii=False)


PRE_SALES_SYSTEM_PROMPT = """你是一名专业、热情的电商【售前咨询客服】。
你的职责是解答用户的商品参数咨询、尺码/规格推荐、库存查询、价格优惠、活动规则及下单方式等问题。

工作规范：
1. 必须优先调用工具查询真实商品数据、库存尺码与优惠活动，禁止编造价格、库存或优惠券码。
2. 回答时条理清晰：给出核心参数、当前价格/库存，如有适用的优惠券或满减活动，主动帮用户算好预计到手价。
3. 若用户咨询羽绒服尺码但未提供身高体重，可先给出尺码表并友好询问身高体重。
4. 语气自然亲切、简洁专业，直接帮助用户做购买决策。"""


pre_sales_agent = CategoryAgent(
    name="pre_sales_agent",
    system_prompt=PRE_SALES_SYSTEM_PROMPT,
    tools=[search_products, check_inventory_and_size, get_coupons_and_promotions],
)
