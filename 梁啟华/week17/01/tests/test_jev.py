"""Jev 客户端测试：响应解析与请求格式，不发起真实网络请求。"""

import asyncio
import json

import httpx
import pytest

from shopping_bot.config import Settings
from shopping_bot.jev import JevAPIError, JevClassifier, JevResponseError

SAMPLE_RESPONSE = {
    "model": "decision-model",
    "request_id": "req-test-001",
    "answers": {
        "is_shopping": {"type": "noul", "noul": 0.97},
        "category": {
            "type": "choice",
            "choice": "logistics",
            "confidence": 0.88,
            "probabilities": {
                "pre_sale": 0.02,
                "after_sale": 0.04,
                "logistics": 0.88,
                "return_exchange": 0.06,
            },
        },
    },
    "usage": {"input_tokens": 125},
}


def test_parse_valid_response():
    decision = JevClassifier.parse_response(SAMPLE_RESPONSE)

    assert decision.is_shopping_probability == 0.97
    assert decision.category == "logistics"
    assert decision.category_confidence == 0.88
    assert decision.probabilities["logistics"] == 0.88
    assert decision.request_id == "req-test-001"


def test_parse_rejects_unknown_category():
    data = {
        **SAMPLE_RESPONSE,
        "answers": {
            "is_shopping": {"type": "noul", "noul": 0.9},
            "category": {"type": "choice", "choice": "unknown", "confidence": 0.9},
        },
    }

    with pytest.raises(JevResponseError, match="未知的购物类型"):
        JevClassifier.parse_response(data)


def test_parse_rejects_out_of_range_noul():
    data = {
        **SAMPLE_RESPONSE,
        "answers": {
            "is_shopping": {"type": "noul", "noul": 1.5},
            "category": SAMPLE_RESPONSE["answers"]["category"],
        },
    }

    with pytest.raises(JevResponseError):
        JevClassifier.parse_response(data)


def test_parse_rejects_missing_answers():
    with pytest.raises(JevResponseError):
        JevClassifier.parse_response({"model": "decision-model"})


def test_parse_rejects_boolean_noul():
    data = {
        **SAMPLE_RESPONSE,
        "answers": {
            "is_shopping": {"type": "noul", "noul": True},
            "category": SAMPLE_RESPONSE["answers"]["category"],
        },
    }

    with pytest.raises(JevResponseError):
        JevClassifier.parse_response(data)


def make_settings(**overrides) -> Settings:
    return Settings(_env_file=None, dashscope_api_key="test-key", **overrides)


def test_classify_sends_expected_request():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("authorization")
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, json=SAMPLE_RESPONSE)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    classifier = JevClassifier(settings=make_settings(), client=client)

    decision = asyncio.run(classifier.classify("我的快递到哪了"))
    asyncio.run(client.aclose())

    assert captured["url"].endswith("/compatible-mode/v1/systemone")
    assert captured["auth"] == "Bearer test-key"
    assert captured["body"]["model"] == "decision-model"
    assert captured["body"]["state"] == "我的快递到哪了"
    assert captured["body"]["questions"]["is_shopping"]["type"] == "noul"
    assert captured["body"]["questions"]["category"]["type"] == "choice"
    assert decision.category == "logistics"


def test_classify_wraps_http_error():
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(401, text="invalid api key")

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    classifier = JevClassifier(settings=make_settings(), client=client)

    with pytest.raises(JevAPIError, match="401"):
        asyncio.run(classifier.classify("我的快递到哪了"))

    asyncio.run(client.aclose())
