"""工作流测试：四类路由、非购物兜底、阈值与异常。"""

from __future__ import annotations

import asyncio

import pytest

from shopping_bot.config import Settings
from shopping_bot.jev import JevAPIError
from shopping_bot.llm import LLMNotConfiguredError
from shopping_bot.schemas import Decision
from shopping_bot.workflow import NON_SHOPPING_REPLY, ShoppingBotWorkflow


def make_settings(**overrides) -> Settings:
    # _env_file=None 确保测试不读取开发者本地的 .env
    return Settings(_env_file=None, **overrides)


class FakeClassifier:
    def __init__(self, decision: Decision | None = None, error: Exception | None = None):
        self.decision = decision
        self.error = error
        self.messages: list[str] = []

    async def classify(self, message: str) -> Decision:
        self.messages.append(message)
        if self.error is not None:
            raise self.error
        assert self.decision is not None
        return self.decision

    async def aclose(self) -> None:
        pass


class FakeChatClient:
    def __init__(self, reply: str = "这是来自 Agent 的回复。"):
        self.reply = reply
        self.calls: list[tuple[str, str]] = []

    async def complete(self, system_prompt: str, user_prompt: str) -> str:
        self.calls.append((system_prompt, user_prompt))
        return self.reply

    async def aclose(self) -> None:
        pass


def make_decision(
    category: str = "logistics",
    shopping: float = 0.92,
    confidence: float = 0.88,
) -> Decision:
    return Decision(
        is_shopping_probability=shopping,
        category=category,  # type: ignore[arg-type]
        category_confidence=confidence,
        probabilities={category: confidence},
        request_id="req-workflow",
    )


def build_workflow(decision=None, error=None, chat=None, **setting_overrides):
    classifier = FakeClassifier(decision=decision, error=error)
    chat = chat or FakeChatClient()
    workflow = ShoppingBotWorkflow(
        settings=make_settings(dashscope_api_key="test-key", **setting_overrides),
        classifier=classifier,
        chat_client=chat,
    )
    return workflow, classifier, chat


@pytest.mark.parametrize(
    ("category", "expected_agent"),
    [
        ("pre_sale", "售前咨询 Agent"),
        ("after_sale", "售后支持 Agent"),
        ("logistics", "物流查询 Agent"),
        ("return_exchange", "退换货 Agent"),
    ],
)
def test_each_category_routes_to_its_agent(category, expected_agent):
    workflow, _, chat = build_workflow(make_decision(category=category))

    result = asyncio.run(workflow.run("我的订单有问题"))

    assert result.is_shopping is True
    assert result.category == category
    assert result.agent == expected_agent
    assert len(chat.calls) == 1
    system_prompt, user_prompt = chat.calls[0]
    assert expected_agent in system_prompt
    assert "我的订单有问题" in user_prompt


def test_non_shopping_returns_fallback_without_calling_llm():
    workflow, _, chat = build_workflow(make_decision(shopping=0.2))

    result = asyncio.run(workflow.run("今天天气怎么样"))

    assert result.is_shopping is False
    assert result.reply == NON_SHOPPING_REPLY
    assert result.reply.startswith("不知道")
    assert result.category is None
    assert result.agent == "non_shopping"
    assert chat.calls == []


def test_threshold_boundary_is_inclusive():
    workflow, _, _ = build_workflow(make_decision(shopping=0.5), shopping_threshold=0.5)
    routed = asyncio.run(workflow.run("这个多少钱"))
    assert routed.is_shopping is True

    workflow, _, _ = build_workflow(make_decision(shopping=0.499), shopping_threshold=0.5)
    rejected = asyncio.run(workflow.run("这个多少钱"))
    assert rejected.is_shopping is False


def test_custom_threshold():
    workflow, _, chat = build_workflow(make_decision(shopping=0.7), shopping_threshold=0.8)

    result = asyncio.run(workflow.run("这个多少钱"))

    assert result.is_shopping is False
    assert chat.calls == []


def test_jev_error_propagates():
    workflow, _, _ = build_workflow(error=JevAPIError(500, "boom"))

    with pytest.raises(JevAPIError):
        asyncio.run(workflow.run("我的快递到哪了"))


def test_missing_api_key_raises_clear_error():
    with pytest.raises(LLMNotConfiguredError, match="DASHSCOPE_API_KEY"):
        ShoppingBotWorkflow(settings=make_settings(dashscope_api_key=""))


def test_empty_message_is_rejected():
    workflow, classifier, _ = build_workflow(make_decision())

    with pytest.raises(ValueError):
        asyncio.run(workflow.run("   "))

    assert classifier.messages == []
