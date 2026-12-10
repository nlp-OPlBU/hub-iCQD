"""回复模型客户端（DeepSeek，OpenAI 兼容接口）。

只做一件事：把 messages + tools 发出去，拿回一条 assistant message。
失败时抛 LLMError，由上层给出可读提示，不静默吞掉。
"""

from __future__ import annotations

import time
from typing import Any

from openai import OpenAI

from .config import Settings


class LLMError(RuntimeError):
    """回复模型不可用。"""


class LLMClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client: OpenAI | None = None

    def _ensure(self) -> OpenAI:
        if self._client is None:
            if not self.settings.llm_configured:
                raise LLMError("未配置 DEEPSEEK_API_KEY")
            self._client = OpenAI(
                api_key=self.settings.llm_key,
                base_url=self.settings.llm_base_url,
                timeout=self.settings.llm_timeout,
            )
        return self._client

    def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> Any:
        client = self._ensure()
        kwargs: dict[str, Any] = {
            "model": self.settings.llm_model,
            "messages": messages,
            "temperature": self.settings.llm_temperature,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        last_error = ""
        for attempt in range(2):
            try:
                response = client.chat.completions.create(**kwargs)
                if not response.choices:
                    raise LLMError("模型没有返回 choices")
                return response.choices[0].message
            except LLMError:
                raise
            except Exception as exc:  # openai 的异常类型较杂，统一收敛
                last_error = str(exc)
                if attempt == 0:
                    time.sleep(1.0)
        raise LLMError(f"回复模型调用失败：{last_error}")
