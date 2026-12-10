"""Jev 决策模型客户端：一次请求同时判断“是否购物”和“购物类型”。

接口文档：
POST https://maas.qianwenaiapi.com/compatible-mode/v1/systemone
模型 decision-model，只返回结构化决策，不生成文本。
"""

from __future__ import annotations

from typing import Any

import httpx

from .config import Settings, get_settings
from .schemas import CATEGORIES, Category, Decision


class JevError(RuntimeError):
    """Jev 调用的基类异常。"""


class JevNotConfiguredError(JevError):
    """没有配置 DASHSCOPE_API_KEY。"""


class JevAPIError(JevError):
    """HTTP 层失败（非 2xx、超时、网络错误）。"""

    def __init__(self, status_code: int | None, message: str) -> None:
        self.status_code = status_code
        super().__init__(message)


class JevResponseError(JevError):
    """响应结构不符合预期。"""


SHOPPING_QUESTION = {
    "type": "noul",
    "instructions": "这条消息是否在咨询购买商品或服务相关的问题？",
    "criteria": {
        "true": "商品咨询、下单、支付、售后、物流、退换货等购物话题",
        "false": "寒暄、常识、新闻、天气、编程等与购物无关的话题",
    },
}

CATEGORY_QUESTION = {
    "type": "choice",
    "instructions": "如果这是购物问题，它属于哪一类？",
    "criteria": {
        "pre_sale": "购买前的商品信息、规格、价格、优惠、库存、选购建议",
        "after_sale": "购买后的质量、维修、保修、安装、使用、投诉、发票",
        "logistics": "发货、快递、单号、配送时效、地址修改、签收",
        "return_exchange": "退货、换货、退款、七天无理由、退换运费",
    },
}


class JevClassifier:
    """封装 systemone 接口，并把响应转换为 Decision。"""

    def __init__(
        self,
        settings: Settings | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._client = client
        self._owns_client = client is None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(self.settings.jev_timeout_seconds)
            )
        return self._client

    async def classify(self, message: str) -> Decision:
        if not self.settings.is_configured:
            raise JevNotConfiguredError(
                "尚未配置 DASHSCOPE_API_KEY。请复制 .env.example 为 .env 并填写密钥。"
            )

        payload = {
            "model": self.settings.jev_model,
            "state": message,
            "questions": {
                "is_shopping": SHOPPING_QUESTION,
                "category": CATEGORY_QUESTION,
            },
        }
        client = await self._get_client()

        try:
            response = await client.post(
                self.settings.jev_endpoint,
                headers={
                    "Authorization": f"Bearer {self.settings.api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
        except httpx.TimeoutException as exc:
            raise JevAPIError(None, "Jev 请求超时，请稍后重试。") from exc
        except httpx.HTTPError as exc:
            raise JevAPIError(None, f"Jev 网络请求失败：{exc}") from exc

        if response.status_code >= 400:
            snippet = response.text.strip().replace("\n", " ")[:300]
            raise JevAPIError(
                response.status_code,
                f"Jev 返回 HTTP {response.status_code}：{snippet or '无响应内容'}",
            )

        try:
            data = response.json()
        except ValueError as exc:
            raise JevResponseError("Jev 返回的不是合法 JSON。") from exc

        return self.parse_response(data)

    @staticmethod
    def parse_response(data: Any) -> Decision:
        """校验并解析 systemone 响应，便于单元测试直接调用。"""
        if not isinstance(data, dict):
            raise JevResponseError("Jev 响应顶层必须是 JSON 对象。")

        answers = data.get("answers")
        if not isinstance(answers, dict):
            raise JevResponseError("Jev 响应缺少 answers 字段。")

        shopping = answers.get("is_shopping")
        if not isinstance(shopping, dict):
            raise JevResponseError("Jev 响应缺少 is_shopping 结果。")
        probability = shopping.get("noul")
        if isinstance(probability, bool) or not isinstance(probability, (int, float)):
            raise JevResponseError("is_shopping.noul 必须是 0–1 的数字。")
        if not 0.0 <= float(probability) <= 1.0:
            raise JevResponseError("is_shopping.noul 超出 0–1 范围。")

        category_answer = answers.get("category")
        if not isinstance(category_answer, dict):
            raise JevResponseError("Jev 响应缺少 category 结果。")

        choice = category_answer.get("choice")
        if choice not in CATEGORIES:
            raise JevResponseError(f"Jev 返回了未知的购物类型：{choice!r}。")

        confidence = category_answer.get("confidence", 0.0)
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
            confidence = 0.0
        confidence = max(0.0, min(1.0, float(confidence)))

        probabilities_raw = category_answer.get("probabilities", {})
        probabilities: dict[str, float] = {}
        if isinstance(probabilities_raw, dict):
            for key, value in probabilities_raw.items():
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    probabilities[str(key)] = float(value)

        request_id = data.get("request_id")
        return Decision(
            is_shopping_probability=float(probability),
            category=choice,  # type: ignore[arg-type]
            category_confidence=confidence,
            probabilities=probabilities,
            request_id=str(request_id) if request_id else "",
            raw=data,
        )

    async def aclose(self) -> None:
        if self._client is not None and self._owns_client:
            await self._client.aclose()
            self._client = None
