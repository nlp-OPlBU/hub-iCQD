"""路由层：把 jev 的概率结果翻译成三种动作，并在 jev 不可用时用规则兜底。

动作只有三种：
- reject  与购物无关 → 回答“我不知道”
- clarify 置信度不足 → 追问一次，不硬分到某一类
- route   进入对应 Agent
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Iterable

from .config import Settings
from .jev import CATEGORIES, JevClient, JevError, JevResult

CATEGORY_LABELS = {
    "presale": "售前咨询",
    "promotion": "优惠促销",
    "payment": "支付发票",
    "logistics": "物流配送",
    "aftersale": "售后支持",
    "returns": "退换货",
    "account": "账户会员",
    "complaint": "投诉建议",
}

REJECT_REPLY = (
    "我不知道。我只能回答购物相关的问题，"
    "比如商品咨询、优惠活动、支付发票、物流进度、售后维修、退换货、账户会员或投诉建议。"
)

CLARIFY_REPLY = (
    "我还不太确定你问的是哪一类，能再补充一句吗？\n"
    "比如：想看商品参数（售前）、问优惠券怎么叠加（优惠）、开票或扣款异常（支付）、"
    "快递到哪了（物流）、坏了要修（售后）、想退货换货（退换货）、"
    "账号登录不上（账户）、想投诉或提建议（投诉）。"
)

# jev 连续失败后短暂跳过，避免每条消息都等一次超时
_FAILURE_COOLDOWN_SECONDS = 60.0
_FAILURE_STREAK_LIMIT = 2

_RULES: dict[str, tuple[str, ...]] = {
    # 顺序即同分时的优先级：更具体的诉求排在前面
    "complaint": (
        "投诉", "态度", "差评", "举报", "维权", "服务差", "客服不回",
        "没人管", "建议你们", "提个建议",
    ),
    "returns": (
        "退货", "退款", "换货", "退差价", "价保", "七天无理由", "退回",
        "想退", "能退", "退吗", "退掉", "能换", "换一个", "换新",
        "补差价", "拒收",
    ),
    "payment": (
        "支付", "付款", "扣款", "扣了两次", "重复扣", "多扣", "花呗",
        "微信支付", "支付宝", "银行卡", "信用卡", "发票", "开票", "抬头",
        "税号", "专票", "普票", "支付失败", "付不了",
    ),
    "logistics": (
        "物流", "快递", "发货", "到货", "运单", "单号", "配送", "签收",
        "派送", "改地址", "包裹", "什么时候到", "几天到", "送到哪", "揽收",
    ),
    "aftersale": (
        "坏了", "故障", "保修", "维修", "售后", "安装", "说明书",
        "不会用", "漏液", "打不开", "不工作", "失灵", "异响", "质量问题",
        "黑屏", "连不上", "发热", "退修", "上门",
    ),
    "account": (
        "账号", "账户", "登录", "登陆", "验证码", "密码", "绑定手机",
        "实名", "地址簿", "会员等级", "积分", "成长值", "换绑",
    ),
    "promotion": (
        "优惠", "优惠券", "券", "满减", "活动", "折扣", "学生认证", "学生价",
        "会员价", "叠加", "双十二", "双11", "大促", "秒杀", "补贴",
        "以旧换新", "凑单", "便宜",
    ),
    "presale": (
        "推荐", "哪个好", "多少钱", "价格", "库存", "有货", "缺货", "参数",
        "对比", "区别", "颜色", "尺码", "支持", "兼容", "分期", "尺寸",
        "重量", "续航", "保修期",
    ),
}


@dataclass
class RouteDecision:
    kind: str
    category: str | None
    is_shopping: float
    category_confidence: float
    source: str
    reason: str
    latency_ms: float = 0.0
    probabilities: dict[str, float] = field(default_factory=dict)
    model: str = ""
    endpoint: str = ""

    @property
    def category_label(self) -> str:
        return CATEGORY_LABELS.get(self.category or "", "未分类")

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "category": self.category,
            "category_label": self.category_label,
            "is_shopping": round(self.is_shopping, 4),
            "category_confidence": round(self.category_confidence, 4),
            "probabilities": {
                key: round(value, 4) for key, value in self.probabilities.items()
            },
            "source": self.source,
            "reason": self.reason,
            "latency_ms": self.latency_ms,
            "model": self.model,
            "endpoint": self.endpoint,
        }


class Router:
    def __init__(self, client: JevClient, settings: Settings) -> None:
        self.client = client
        self.settings = settings
        self._failures = 0
        self._blocked_until = 0.0

    def decide(
        self, text: str, history: Iterable[dict[str, str]] = ()
    ) -> RouteDecision:
        if not self.settings.jev_configured:
            reason = (
                "MOCK_ROUTER 已开启"
                if self.settings.mock_router
                else "未配置 DASHSCOPE_API_KEY"
            )
            return self._rule_decision(text, reason)

        if time.monotonic() < self._blocked_until:
            return self._rule_decision(text, "jev 近期连续失败，暂用规则兜底")

        try:
            result = self.client.decide(text, history)
        except JevError as exc:
            self._failures += 1
            if self._failures >= _FAILURE_STREAK_LIMIT:
                self._blocked_until = time.monotonic() + _FAILURE_COOLDOWN_SECONDS
            return self._rule_decision(text, f"jev 不可用：{exc}")

        self._failures = 0
        return self._from_jev(result)

    # ---------------- jev 分支 ----------------

    def _from_jev(self, result: JevResult) -> RouteDecision:
        shop_threshold = self.settings.shop_threshold
        category_threshold = self.settings.category_threshold

        base = dict(
            is_shopping=result.is_shopping,
            category_confidence=result.category_confidence,
            source="jev",
            latency_ms=result.latency_ms,
            probabilities=result.probabilities,
            model=result.model,
            endpoint=result.endpoint,
        )

        if result.is_shopping < shop_threshold:
            return RouteDecision(
                kind="reject",
                category=None,
                reason=(
                    f"购物相关性 {result.is_shopping:.2f} < 阈值 {shop_threshold:.2f}"
                ),
                **base,
            )

        if result.category is None:
            return RouteDecision(
                kind="clarify",
                category=None,
                reason="jev 未给出有效类目",
                **base,
            )

        if result.category_confidence < category_threshold:
            return RouteDecision(
                kind="clarify",
                category=result.category,
                reason=(
                    f"类目置信度 {result.category_confidence:.2f} "
                    f"< 阈值 {category_threshold:.2f}"
                ),
                **base,
            )

        return RouteDecision(
            kind="route",
            category=result.category,
            reason=(
                f"购物相关性 {result.is_shopping:.2f}，"
                f"{CATEGORY_LABELS[result.category]} 置信度 "
                f"{result.category_confidence:.2f}"
            ),
            **base,
        )

    # ---------------- 规则兜底 ----------------

    def _rule_decision(self, text: str, reason: str) -> RouteDecision:
        lowered = text.lower()
        hits = {
            category: [word for word in words if word in lowered]
            for category, words in _RULES.items()
        }
        hits = {category: words for category, words in hits.items() if words}

        if not hits:
            return RouteDecision(
                kind="reject",
                category=None,
                is_shopping=0.0,
                category_confidence=0.0,
                source="rule",
                reason=f"{reason}；未命中购物关键词",
                probabilities={},
            )

        total = sum(len(words) for words in hits.values())
        probabilities = {
            category: len(words) / total for category, words in hits.items()
        }
        category = max(probabilities, key=probabilities.get)
        confidence = probabilities[category]
        matched = "、".join(hits[category][:3])

        return RouteDecision(
            kind="route",
            category=category,
            is_shopping=0.6,
            category_confidence=round(confidence, 4),
            source="rule",
            reason=f"{reason}；命中「{matched}」",
            probabilities=probabilities,
        )


def categories_in_order() -> tuple[str, ...]:
    return CATEGORIES
