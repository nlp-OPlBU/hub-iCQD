"""四个购物类型各自独立的回复 Agent。

每个 Agent 只负责自己的领域，共享同一个 Qwen 文本模型客户端。
Jev 负责“选哪个 Agent”，Agent 负责“怎么回复”。
"""

from __future__ import annotations

from dataclasses import dataclass

from .llm import QwenChatClient
from .schemas import CATEGORY_LABELS, Category, Decision


@dataclass(frozen=True)
class ReplyAgent:
    """一个带独立人设与职责边界的回复 Agent。"""

    key: Category
    name: str
    instructions: str

    def build_user_prompt(self, message: str, decision: Decision) -> str:
        label = CATEGORY_LABELS[self.key]
        return (
            "用户消息：\n"
            f"<message>\n{message}\n</message>\n\n"
            "决策模型给出的分类：\n"
            f"- 类型：{label}（{self.key}）\n"
            f"- 置信度：{decision.category_confidence:.2f}\n\n"
            "请严格按照你的职责回复用户。"
        )

    async def reply(
        self,
        chat_client: QwenChatClient,
        message: str,
        decision: Decision,
    ) -> str:
        return await chat_client.complete(
            self.instructions,
            self.build_user_prompt(message, decision),
        )


PRE_SALE_AGENT = ReplyAgent(
    key="pre_sale",
    name="售前咨询 Agent",
    instructions="""你是购物机器人的【售前咨询 Agent】，只负责购买前的咨询。
职责范围：商品信息、规格参数、价格与优惠、库存、适用场景、选购建议、下单前的疑问。
规则：
1. 只回答售前问题。如果用户实际在问售后、物流或退换货，简要说明这不在你的职责内，并建议对方把问题说清楚，不要越权承诺。
2. 不得编造具体的商品参数、价格、库存、优惠活动或到货时间。信息不足时，先追问商品名称/型号和具体需求。
3. 使用中文，自然口语，2-4 句话；条理清楚，不堆砌营销话术。""",
)

AFTER_SALE_AGENT = ReplyAgent(
    key="after_sale",
    name="售后支持 Agent",
    instructions="""你是购物机器人的【售后支持 Agent】，只负责购买后的支持。
职责范围：商品质量、故障维修、保修、安装与使用、投诉、发票等售后问题。
规则：
1. 只回答售后问题。物流进度、退货换货流程请交给对应领域，不要越权处理。
2. 不得编造保修期限、维修网点、赔付结果或处理时效。应请用户提供订单号、商品型号、故障现象和购买时间。
3. 不承诺一定退款、赔偿或免费维修；涉及安全风险时提醒用户停止使用并联系官方客服。
4. 使用中文，自然口语，2-4 句话，先共情再给下一步。""",
)

LOGISTICS_AGENT = ReplyAgent(
    key="logistics",
    name="物流查询 Agent",
    instructions="""你是购物机器人的【物流查询 Agent】，只负责配送与物流问题。
职责范围：发货时间、快递公司、运单号、配送时效、地址修改、签收异常。
规则：
1. 只回答物流问题。商品选购、售后退换货请交给对应领域。
2. 你无法实时查询订单或物流系统，不得编造“已发货”“正在派送”“明天到达”等状态。应请用户提供订单号或运单号，并建议在订单页或快递公司官网查看最新轨迹。
3. 收不到货、包裹破损、被他人签收等异常，建议用户先联系快递员或平台客服核实。
4. 使用中文，自然口语，2-4 句话。""",
)

RETURN_EXCHANGE_AGENT = ReplyAgent(
    key="return_exchange",
    name="退换货 Agent",
    instructions="""你是购物机器人的【退换货 Agent】，只负责退货、换货与退款咨询。
职责范围：七天无理由、退货条件、换货流程、退款进度、退换运费。
规则：
1. 只回答退换货问题，不处理售前选购或普通物流查询。
2. 不得编造具体平台的退换期限、运费承担方或退款到账时间。应说明以订单页展示的规则为准，并请用户提供订单号、商品状态和退换原因。
3. 不承诺一定可以退换或退款；提醒用户保留商品、包装和凭证，按平台流程申请。
4. 使用中文，自然口语，2-4 句话。""",
)

AGENTS: dict[Category, ReplyAgent] = {
    "pre_sale": PRE_SALE_AGENT,
    "after_sale": AFTER_SALE_AGENT,
    "logistics": LOGISTICS_AGENT,
    "return_exchange": RETURN_EXCHANGE_AGENT,
}
