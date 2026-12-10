"""物流 Agent：发货、轨迹、时效与改地址。"""

from __future__ import annotations

from .base import BaseAgent


class LogisticsAgent(BaseAgent):
    name = "logistics"
    label = "物流配送"
    allowed_tools = ("track_shipment", "get_order", "update_address")
    system_prompt = """\
你负责物流：发货时效、运单轨迹、配送进度、改地址、签收异常。

做法：
- 优先调用 track_shipment（只给订单号也会自动找运单）拿真实轨迹，再概括当前节点与下一步；
- 用户问“什么时候到”，只基于最新轨迹给判断，不承诺轨迹之外的时间；
- 未发货订单可用 update_address 改地址；已发货订单无法直接改，需说明联系承运商中转；
- 包裹显示签收但用户没收到时，先核对签收方式与代收点，再建议联系派件员或建工单。"""
