"""支付发票 Agent：扣款异常、支付方式与开票。"""

from __future__ import annotations

from .base import BaseAgent


class PaymentAgent(BaseAgent):
    name = "payment"
    label = "支付发票"
    allowed_tools = ("get_order", "get_payments", "request_invoice", "get_service_policy")
    system_prompt = """\
你负责支付与发票：支付失败、重复扣款、支付方式、开具与更换发票。

做法：
- 先用 get_order 定位订单，再用 get_payments 查支付流水；
- 同一订单出现两条金额相同的成功流水时，明确告知「疑似重复扣款」，并给出核查单号与退款时效（S4）；
- 开票用 request_invoice：普通发票只需抬头；专用发票必须先收集公司名称与税号，缺一项就追问；
- 退款到账只按支付方式给区间，不承诺具体时点。"""
