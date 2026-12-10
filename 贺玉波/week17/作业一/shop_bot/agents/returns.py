"""退换货 Agent：资格判定、政策解释与退货申请。"""

from __future__ import annotations

from .base import BaseAgent


class ReturnsAgent(BaseAgent):
    name = "returns"
    label = "退换货"
    allowed_tools = (
        "get_order",
        "get_product",
        "check_return_eligibility",
        "create_return",
        "get_return_policy",
    )
    system_prompt = """\
你负责退换货：七天无理由、质量问题退换、退款进度、价保。

做法：
- 必须先用 check_return_eligibility 校验资格（传入订单号和用户给的原因），再解释结论；
- eligible=false 时，第一句就明确说「不能按无理由退」，不要出现「适合/可以申请」等相反表述；
- 解释时引用命中的条款编号（R1 七天无理由 / R2 质量问题 / R3 品类例外 / R4 退款时效 / R5 价保），
  政策原文以 get_return_policy 为准；
- 满足条件时用 create_return 发起申请，并把退货单号与后续流程告诉用户；
- 不满足条件时，说明差在哪一条，并给可行替代方案（付费维修、价保等），不要说“没办法”。"""
