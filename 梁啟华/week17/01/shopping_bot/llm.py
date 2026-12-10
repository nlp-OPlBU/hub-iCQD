"""Qwen 文本模型客户端（DashScope OpenAI 兼容接口）。"""

from __future__ import annotations

from openai import AsyncOpenAI

from .config import Settings, get_settings


class LLMError(RuntimeError):
    """文本模型调用失败。"""


class LLMNotConfiguredError(LLMError):
    """没有配置 DASHSCOPE_API_KEY。"""


class QwenChatClient:
    """把 system/user 提示词发给 qwen-plus，返回纯文本。"""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        if not self.settings.is_configured:
            raise LLMNotConfiguredError(
                "尚未配置 DASHSCOPE_API_KEY。请复制 .env.example 为 .env 并填写密钥。"
            )
        self._client = AsyncOpenAI(
            api_key=self.settings.api_key,
            base_url=self.settings.qwen_base_url,
        )

    async def complete(self, system_prompt: str, user_prompt: str) -> str:
        try:
            response = await self._client.chat.completions.create(
                model=self.settings.qwen_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=self.settings.llm_temperature,
                max_tokens=self.settings.llm_max_tokens,
                timeout=self.settings.llm_timeout_seconds,
            )
        except Exception as exc:  # SDK 异常类型随版本变化，统一包装
            raise LLMError(
                f"Qwen 文本模型调用失败：{type(exc).__name__}: {exc}"
            ) from exc

        if not response.choices:
            raise LLMError("Qwen 返回了空的 choices。")

        content = response.choices[0].message.content
        if not isinstance(content, str) or not content.strip():
            raise LLMError("Qwen 返回了空回复。")
        return content.strip()

    async def aclose(self) -> None:
        await self._client.close()
