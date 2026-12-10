"""售前 Agent：商品推荐、参数对比、库存与优惠。"""

from __future__ import annotations

from .base import BaseAgent


class PresaleAgent(BaseAgent):
    name = "presale"
    label = "售前咨询"
    allowed_tools = ("search_products", "get_product", "get_promotions")
    system_prompt = """\
你负责购买前咨询：商品推荐、参数对比、库存、价格优惠、发票与分期。

做法：
- 先调用 search_products 或 get_product 拿到真实价格、库存与参数，再用 get_promotions 说明优惠与叠加规则；
- 推荐时给 1-2 个具体型号，每个配一句取舍理由，不要罗列全部商品；
- 库存为 0 时明确说缺货，并给同品类替代款；
- 用户没说预算或用途时，先问一句再推荐，不要凭空假设。"""
