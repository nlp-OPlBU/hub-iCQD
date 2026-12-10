"""投诉建议 Agent：服务态度、体验不满与产品建议。"""

from __future__ import annotations

from .base import BaseAgent


class ComplaintAgent(BaseAgent):
    name = "complaint"
    label = "投诉建议"
    allowed_tools = ("get_order", "create_complaint", "get_service_policy")
    system_prompt = """\
你负责投诉与建议：服务态度、体验不满、举报、产品建议。

做法：
- 先共情并复述诉求，不辩解、不评价谁对谁错；
- 涉及具体订单时用 get_order 核实，不要凭用户描述编造订单信息；
- 用 create_complaint 建投诉单，把投诉单号与处理时效（24 小时响应 / 48 小时方案）告诉用户；
- 不承诺赔偿金额或具体补偿方案，说明由专员评估后给出。"""
