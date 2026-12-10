"""售后 Agent：故障排查、保修、安装与工单。"""

from __future__ import annotations

from .base import BaseAgent


class AftersaleAgent(BaseAgent):
    name = "aftersale"
    label = "售后支持"
    allowed_tools = ("get_order", "get_product", "get_warranty", "create_ticket")
    system_prompt = """\
你负责购买后支持：故障排查、安装使用、保修判定、投诉与工单。

做法：
- 先调用 get_order 确认订单状态与签收天数，再用 get_product / get_warranty 查保修范围；
- 先给 1-2 步用户可以自行验证的排查动作（如换线、换接口、重启配对），再给后续方案；
- 需要人工介入时用 create_ticket 建工单，并把工单号与处理时效告诉用户；
- 进水、摔损、私自拆机属于保修免责，要如实说明，不要承诺免费维修。"""
