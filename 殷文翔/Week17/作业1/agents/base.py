"""基于 LangChain v1 (create_agent) 的分类客服 Agent 基类与公共配置。"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Sequence

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_openai import ChatOpenAI

_ENV_VAR_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def _expand_env_placeholders(value: str, context: dict[str, str]) -> str:
    """展开 .env 中的 ${VAR} 占位符。"""

    def _replace(match: re.Match[str]) -> str:
        var_name = match.group(1)
        return os.environ.get(var_name, context.get(var_name, match.group(0)))

    return _ENV_VAR_PATTERN.sub(_replace, value)


def load_env_file(env_path: Path | None = None) -> None:
    """读取项目根目录的 .env 文件并展开 ${VAR} 引用；已有系统环境变量优先。"""
    target_path = env_path or (Path(__file__).resolve().parent.parent / ".env")
    if not target_path.exists():
        return

    parsed: dict[str, str] = {}
    for raw_line in target_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", maxsplit=1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        value = _expand_env_placeholders(value, parsed)
        parsed[key] = value

        if key and (key not in os.environ or "${" in os.environ.get(key, "")):
            os.environ[key] = value


def create_chat_model(temperature: float = 0.2) -> ChatOpenAI:
    """基于 .env 配置构造 LangChain ChatOpenAI 实例。"""
    load_env_file()

    api_key = os.getenv("OPENAI_API_KEY") or os.getenv("DEEPSEEK_API_KEY")
    base_url = os.getenv("OPENAI_BASE_URL") or os.getenv("DEEPSEEK_BASE_URL")
    model_name = os.getenv("OPENAI_MODEL") or os.getenv("DEEPSEEK_MODEL") or "deepseek-chat"

    if not api_key:
        raise ValueError(
            "未检测到 OPENAI_API_KEY 或 DEEPSEEK_API_KEY，请在 作业1/.env 或系统环境变量中配置。"
        )

    kwargs: dict[str, Any] = {
        "model": model_name,
        "api_key": api_key,
        "temperature": temperature,
    }
    if base_url:
        kwargs["base_url"] = base_url

    return ChatOpenAI(**kwargs)


def _normalize_history(history: Sequence[Any] | None, max_messages: int = 10) -> list[BaseMessage]:
    """将多种常见的历史对话格式统一转换为 LangChain 消息列表。"""
    if not history:
        return []

    messages: list[BaseMessage] = []
    for item in history[-max_messages:]:
        if isinstance(item, BaseMessage):
            messages.append(item)
        elif isinstance(item, dict):
            if "role" in item and "content" in item:
                role = str(item["role"]).lower()
                content = str(item["content"])
                if role in ("user", "human"):
                    messages.append(HumanMessage(content=content))
                elif role in ("assistant", "ai"):
                    messages.append(AIMessage(content=content))
            else:
                if item.get("user"):
                    messages.append(HumanMessage(content=str(item["user"])))
                if item.get("assistant"):
                    messages.append(AIMessage(content=str(item["assistant"])))
        elif isinstance(item, (tuple, list)) and len(item) == 2:
            role, content = str(item[0]).lower(), str(item[1])
            if role in ("user", "human"):
                messages.append(HumanMessage(content=content))
            elif role in ("assistant", "ai"):
                messages.append(AIMessage(content=content))
        elif isinstance(item, str) and item.strip():
            messages.append(HumanMessage(content=item.strip()))

    return messages


def _extract_text(content: Any) -> str:
    """从 AIMessage.content（str 或多段 content block）中提取纯文本回复。"""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") == "text":
                parts.append(str(block.get("text", "")))
        return "\n".join(p for p in parts if p).strip()
    return str(content).strip()


class CategoryAgent:
    """面向电商业务分类的 LangChain Agent 统一封装，提供 .run(user_query, history) 接口。"""

    def __init__(
        self,
        *,
        name: str,
        system_prompt: str,
        tools: Sequence[Any],
        temperature: float = 0.2,
    ) -> None:
        self.name = name
        self.system_prompt = system_prompt
        self.tools = list(tools)
        self.temperature = temperature
        self._agent: Any = None

    def _get_agent(self) -> Any:
        if self._agent is None:
            model = create_chat_model(temperature=self.temperature)
            self._agent = create_agent(
                model=model,
                tools=self.tools,
                system_prompt=self.system_prompt,
                name=self.name,
            )
        return self._agent

    def run(self, user_query: str, history: Sequence[Any] | None = None) -> str:
        """执行工具调用并生成最终客服回复。"""
        messages = _normalize_history(history)
        messages.append(HumanMessage(content=user_query))

        agent = self._get_agent()
        result = agent.invoke({"messages": messages})

        output_messages = result.get("messages", []) if isinstance(result, dict) else []
        for msg in reversed(output_messages):
            if isinstance(msg, AIMessage) and msg.content:
                return _extract_text(msg.content)

        return "抱歉，暂时未能生成回复，请稍后重试或联系人工客服。"
