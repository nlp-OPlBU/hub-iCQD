"""离线测试：不访问 jev 与 DeepSeek，用假对象验证分支与工具规则。

运行：python -m pytest tests -q  或  python -m unittest discover -s tests
"""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault("DASHSCOPE_API_KEY", "test-key")
os.environ["MOCK_ROUTER"] = "0"

from shop_bot.agents import AGENT_CLASSES, AgentReply  # noqa: E402
from shop_bot.chat import ChatBot  # noqa: E402
from shop_bot.config import Settings  # noqa: E402
from shop_bot.jev import JevClient, JevError, JevResult  # noqa: E402
from shop_bot.router import CLARIFY_REPLY, REJECT_REPLY, Router  # noqa: E402
from shop_bot.tools import (  # noqa: E402
    ToolRegistry,
    check_return_eligibility,
    create_return,
    get_account,
    quote_price,
)

SETTINGS = Settings()


def make_result(
    is_shopping: float,
    category: str | None,
    confidence: float,
    probabilities: dict[str, float] | None = None,
) -> JevResult:
    return JevResult(
        is_shopping=is_shopping,
        category=category,
        category_confidence=confidence,
        probabilities=probabilities
        or ({category: confidence} if category else {}),
        latency_ms=42.0,
        endpoint="https://example.invalid/systemone",
        model="decision-model",
    )


class FakeJev:
    def __init__(self, result: JevResult | None = None, error: Exception | None = None):
        self.result = result
        self.error = error
        self.calls = 0

    def decide(self, text, history=()):
        self.calls += 1
        if self.error:
            raise self.error
        assert self.result is not None
        return self.result


class FakeAgent:
    def __init__(self, text: str = "这是 Agent 的回答"):
        self.text = text
        self.calls = 0

    def reply(self, message, history=()):
        self.calls += 1
        return AgentReply(
            text=self.text,
            tool_calls=[{"name": "get_order", "arguments": '{"order_id":"X"}', "ok": True}],
            rounds=1,
            latency_ms=5.0,
        )


class RouterTest(unittest.TestCase):
    def test_irrelevant_question_rejected(self):
        router = Router(FakeJev(make_result(0.12, None, 0.0)), SETTINGS)
        decision = router.decide("帮我写一个快速排序")
        self.assertEqual(decision.kind, "reject")
        self.assertIsNone(decision.category)
        self.assertEqual(decision.source, "jev")

    def test_confident_category_routed(self):
        router = Router(
            FakeJev(
                make_result(
                    0.93,
                    "logistics",
                    0.88,
                    {"presale": 0.02, "aftersale": 0.04, "logistics": 0.88, "returns": 0.06},
                )
            ),
            SETTINGS,
        )
        decision = router.decide("我的快递到哪了")
        self.assertEqual(decision.kind, "route")
        self.assertEqual(decision.category, "logistics")

    def test_low_confidence_needs_clarify(self):
        router = Router(FakeJev(make_result(0.8, "returns", 0.4)), SETTINGS)
        decision = router.decide("这个能退吗")
        self.assertEqual(decision.kind, "clarify")
        self.assertEqual(decision.category, "returns")

    def test_jev_failure_falls_back_to_rules(self):
        router = Router(FakeJev(error=JevError("boom")), SETTINGS)
        decision = router.decide("我的快递到哪了")
        self.assertEqual(decision.source, "rule")
        self.assertEqual(decision.kind, "route")
        self.assertEqual(decision.category, "logistics")

    def test_rule_fallback_rejects_irrelevant(self):
        router = Router(FakeJev(error=JevError("boom")), SETTINGS)
        decision = router.decide("今天北京天气怎么样")
        self.assertEqual(decision.kind, "reject")
        self.assertEqual(decision.source, "rule")

    def test_rule_fallback_new_categories(self):
        router = Router(FakeJev(error=JevError("boom")), SETTINGS)
        cases = {
            "能开增值税专用发票吗": "payment",
            "订单好像扣了两次款": "payment",
            "优惠券能和学生折扣叠加吗": "promotion",
            "账号登录不上，收不到验证码": "account",
            "我要投诉客服态度": "complaint",
            "建议你们增加夜间配送选项": "complaint",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(router.decide(text).category, expected)


class JevParseTest(unittest.TestCase):
    def test_parse_official_sample(self):
        payload = {
            "model": "decision-model",
            "answers": {
                "is_shopping": {"type": "noul", "noul": 0.93},
                "category": {
                    "type": "choice",
                    "choice": "logistics",
                    "confidence": 0.88,
                    "probabilities": {
                        "presale": 0.02,
                        "aftersale": 0.04,
                        "logistics": 0.88,
                        "returns": 0.06,
                    },
                },
            },
            "latency_ms": 52.9,
        }
        result = JevClient(SETTINGS)._parse(payload, "http://x", 10.0)
        self.assertAlmostEqual(result.is_shopping, 0.93)
        self.assertEqual(result.category, "logistics")
        self.assertAlmostEqual(result.category_confidence, 0.88)
        self.assertEqual(result.probabilities["returns"], 0.06)


class ToolRuleTest(unittest.TestCase):
    def test_return_window_expired(self):
        result = check_return_eligibility("O2026112300002", "不想要了")
        self.assertTrue(result["ok"])
        self.assertFalse(result["eligible"])
        self.assertEqual(result["rule"], "R1")

    def test_keyboard_unopened_exception(self):
        result = check_return_eligibility("O2026120200004", "不想要了")
        self.assertFalse(result["eligible"])
        self.assertEqual(result["rule"], "R3")

    def test_quality_issue_allowed_within_15_days(self):
        result = check_return_eligibility("O2026120200004", "按键失灵，质量问题")
        self.assertTrue(result["eligible"])
        self.assertEqual(result["rule"], "R2")

    def test_pending_shipment_not_returnable(self):
        result = check_return_eligibility("O2026120500003", "不想要了")
        self.assertFalse(result["eligible"])

    def test_create_return_blocks_ineligible(self):
        result = create_return("O2026112300002", "不想要了")
        self.assertFalse(result["ok"])

    def test_tool_whitelist(self):
        registry = ToolRegistry(("get_order",))
        blocked = registry.call("create_return", '{"order_id":"O2026112800001"}')
        self.assertFalse(blocked["ok"])

    def test_quote_price_picks_best_promotion(self):
        result = quote_price("P1001", 1)
        self.assertTrue(result["ok"])
        self.assertEqual(result["subtotal"], 399)
        self.assertEqual(result["best"]["promotion_id"], "PR1")
        self.assertEqual(result["best"]["payable"], 369)

    def test_quote_price_percent_promotion(self):
        result = quote_price("P1004", 1)
        self.assertTrue(result["ok"])
        self.assertEqual(result["best"]["promotion_id"], "PR3")
        self.assertEqual(result["best"]["payable"], 189.05)

    def test_account_loaded(self):
        result = get_account()
        self.assertTrue(result["ok"])
        self.assertEqual(result["account"]["member_level"], "黄金会员")
        self.assertEqual(len(result["account"]["coupons"]), 2)


class ChatFlowTest(unittest.TestCase):
    def build_bot(self, jev: FakeJev) -> tuple[ChatBot, FakeAgent]:
        bot = ChatBot(SETTINGS)
        bot.router = Router(jev, SETTINGS)
        agent = FakeAgent()
        bot.agents = {name: agent for name in AGENT_CLASSES}
        return bot, agent

    def test_reject_does_not_call_agent(self):
        bot, agent = self.build_bot(FakeJev(make_result(0.1, None, 0.0)))
        result = bot.chat("讲个笑话", "t1")
        self.assertEqual(result.reply, REJECT_REPLY)
        self.assertEqual(agent.calls, 0)
        self.assertIsNone(result.agent)

    def test_clarify_once_then_route(self):
        bot, agent = self.build_bot(FakeJev(make_result(0.8, "returns", 0.3)))
        first = bot.chat("这个能退吗", "t2")
        self.assertEqual(first.reply, CLARIFY_REPLY)
        self.assertEqual(agent.calls, 0)

        second = bot.chat("就是耳机，不想要了", "t2")
        self.assertEqual(agent.calls, 1)
        self.assertEqual(second.agent, "returns")

    def test_routed_answer_and_tools(self):
        bot, agent = self.build_bot(FakeJev(make_result(0.95, "logistics", 0.9)))
        result = bot.chat("快递到哪了", "t3")
        self.assertEqual(result.agent, "logistics")
        self.assertEqual(result.reply, "这是 Agent 的回答")
        self.assertEqual(result.tool_calls[0]["name"], "get_order")


if __name__ == "__main__":
    unittest.main()
