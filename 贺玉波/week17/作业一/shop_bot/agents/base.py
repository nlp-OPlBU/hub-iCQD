"""Agent 基类：一次 system prompt + 白名单工具的 tool-calling 循环。

四个业务 Agent 只在 prompt 与工具集上不同，执行逻辑完全复用。
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Iterable

from ..config import Settings
from ..llm import LLMClient, LLMError
from ..tools import ToolRegistry

COMMON_RULES = """\
硬性规则：
1. 价格、库存、订单状态、运单号、时效、政策条款，只能来自工具返回，不许推测或编造。
2. 工具没有返回的信息，就直说查不到，并告诉用户需要提供什么（如订单号）。
3. 回答用中文，控制在 4 句话以内；先给结论，再给必要细节，不要重复用户的话。
4. 只在购物场景内回答；用户转向无关话题时，回答“我不知道”。
5. 需要用户确认的动作（改地址、发起退货），先复述关键信息再确认，不要替用户做决定。"""


@dataclass
class AgentReply:
    text: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    rounds: int = 0
    latency_ms: float = 0.0


class BaseAgent:
    name: str = "base"
    label: str = "购物助手"
    system_prompt: str = ""
    allowed_tools: tuple[str, ...] = ()

    def __init__(self, llm: LLMClient, settings: Settings) -> None:
        self.llm = llm
        self.settings = settings
        self.tools = ToolRegistry(self.allowed_tools)

    def build_system_prompt(self) -> str:
        return (
            f"你是「星野商城」的{self.label}助手，今天是 {date.today()}。\n"
            f"{self.system_prompt}\n\n"
            f"{COMMON_RULES}\n\n"
            "演示环境可用订单号：O2026112800001（键盘·运输中）、"
            "O2026112300002（耳机·已签收9天）、O2026120500003（显示器·待发货·疑似重复扣款）、"
            "O2026120200004（磁轴键盘·已签收3天）、O2026120700005（手表·已取消）。"
            "演示用户：u_1001（黄金会员，2 张券）、u_1002（普通会员）。"
        )

    def reply(
        self, message: str, history: Iterable[dict[str, str]] = ()
    ) -> AgentReply:
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": self.build_system_prompt()}
        ]
        recent = [
            {"role": item["role"], "content": item["content"]}
            for item in history
            if item.get("role") in {"user", "assistant"} and item.get("content")
        ][-self.settings.max_history_messages :]
        messages.extend(recent)
        messages.append({"role": "user", "content": message})

        started = time.perf_counter()
        tool_calls: list[dict[str, Any]] = []
        schemas = self.tools.schemas()

        for round_index in range(self.settings.max_tool_rounds + 1):
            force_answer = round_index >= self.settings.max_tool_rounds
            msg = self.llm.complete(messages, tools=None if force_answer else schemas)
            calls = getattr(msg, "tool_calls", None) or []

            if not calls:
                text = (getattr(msg, "content", "") or "").strip()
                return AgentReply(
                    text=text or "这个问题我暂时查不到，可以补充一下订单号或商品名吗？",
                    tool_calls=tool_calls,
                    rounds=round_index,
                    latency_ms=round((time.perf_counter() - started) * 1000, 1),
                )

            messages.append(
                {
                    "role": "assistant",
                    "content": getattr(msg, "content", "") or "",
                    "tool_calls": [
                        {
                            "id": call.id,
                            "type": "function",
                            "function": {
                                "name": call.function.name,
                                "arguments": call.function.arguments,
                            },
                        }
                        for call in calls
                    ],
                }
            )

            for call in calls:
                result = self.tools.call(call.function.name, call.function.arguments)
                tool_calls.append(
                    {
                        "name": call.function.name,
                        "arguments": call.function.arguments,
                        "ok": bool(result.get("ok", False)),
                    }
                )
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.id,
                        "content": json.dumps(result, ensure_ascii=False)[:4000],
                    }
                )

        raise LLMError("工具调用轮次耗尽且未生成回答")
