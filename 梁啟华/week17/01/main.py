"""命令行入口。

用法：
    python main.py -q "我的快递到哪了"   # 单次提问
    python main.py                        # 交互模式
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from shopping_bot.config import get_settings
from shopping_bot.jev import JevError
from shopping_bot.llm import LLMError
from shopping_bot.schemas import ChatResponse
from shopping_bot.workflow import ShoppingBotWorkflow

KEY_GUIDE = """尚未配置 DASHSCOPE_API_KEY。请按以下步骤配置：
  1. 复制 .env.example 为 .env：cp .env.example .env
  2. 在 .env 中填写 DASHSCOPE_API_KEY=你的密钥
  3. 重新运行：python main.py -q "你的问题"
"""


def force_utf8() -> None:
    """Windows 控制台默认 GBK，中文输出容易乱码。"""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")


def print_result(result: ChatResponse, debug: bool = False) -> None:
    print(f"\n机器人：{result.reply}")
    if result.is_shopping:
        confidence = result.confidence if result.confidence is not None else 0.0
        print(
            f"[分类] {result.category_label}（{result.category}）"
            f" 置信度 {confidence:.0%}  Agent：{result.agent}"
        )
    else:
        print(
            f"[分类] 非购物（购物概率 {result.shopping_probability:.0%}），"
            "已返回“不知道”，未调用回复模型"
        )

    if debug:
        print(f"[调试] 购物概率={result.shopping_probability:.4f}")
        if result.probabilities:
            dist = "，".join(
                f"{key}={value:.2f}" for key, value in sorted(result.probabilities.items())
            )
            print(f"[调试] 类型概率：{dist}")
        if result.request_id:
            print(f"[调试] Jev request_id：{result.request_id}")


async def ask(workflow: ShoppingBotWorkflow, message: str, debug: bool) -> None:
    try:
        result = await workflow.run(message)
    except JevError as exc:
        print(f"\n[Jev 决策失败] {exc}")
        return
    except LLMError as exc:
        print(f"\n[回复生成失败] {exc}")
        return
    print_result(result, debug=debug)


async def interactive(workflow: ShoppingBotWorkflow, debug: bool) -> None:
    print("Jev 购物机器人已启动。输入问题开始对话。")
    print("命令：/quit 退出，/debug 切换概率显示\n")

    while True:
        try:
            message = input("你：").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n再见。")
            break

        if not message:
            continue
        if message in {"/quit", "/exit"}:
            print("再见。")
            break
        if message == "/debug":
            debug = not debug
            print(f"[调试] 概率显示已{'开启' if debug else '关闭'}")
            continue

        await ask(workflow, message, debug)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="基于 Jev 的购物对话机器人")
    parser.add_argument("-q", "--question", help="只执行一个问题；省略则进入交互模式")
    parser.add_argument(
        "--debug",
        action="store_true",
        help="显示购物概率、类型概率与 Jev request_id",
    )
    return parser


async def amain(args: argparse.Namespace) -> int:
    settings = get_settings()
    if not settings.is_configured:
        print(KEY_GUIDE)
        return 1

    workflow = ShoppingBotWorkflow(settings)
    try:
        if args.question:
            await ask(workflow, args.question, debug=args.debug)
        else:
            await interactive(workflow, debug=args.debug)
    finally:
        await workflow.aclose()
    return 0


def main() -> None:
    force_utf8()
    parser = build_parser()
    raise SystemExit(asyncio.run(amain(parser.parse_args())))


if __name__ == "__main__":
    main()
