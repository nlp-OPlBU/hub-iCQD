"""命令行入口：交互对话、单条提问、端点探测、启动 Web 服务。

用法：
    python run.py                     # 交互式（默认会话 default）
    python run.py --ask "键盘还有货吗"
    python run.py --probe             # 探测 jev 接入域名与鉴权方式
    python run.py --serve --port 8000 # 启动 Web UI
    python run.py --mock-router       # 跳过 jev，用规则兜底联调
"""

from __future__ import annotations

import argparse
import os
import sys


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="星野商城购物对话机器人")
    parser.add_argument("--ask", help="单条提问后退出")
    parser.add_argument("--session", default="default", help="会话 ID")
    parser.add_argument("--probe", action="store_true", help="探测 jev 接入端点")
    parser.add_argument("--serve", action="store_true", help="启动 FastAPI 服务")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--mock-router",
        action="store_true",
        help="跳过 jev，直接用关键词规则路由（无 DASHSCOPE_API_KEY 时联调）",
    )
    return parser


def print_decision(decision) -> None:
    tag = {"reject": "拒答", "clarify": "澄清", "route": "路由"}.get(
        decision.kind, decision.kind
    )
    probs = " ".join(
        f"{key}={value:.2f}"
        for key, value in sorted(
            decision.probabilities.items(), key=lambda item: -item[1]
        )
    )
    print(
        f"[{decision.source}] {tag} → {decision.category_label} | "
        f"p购物={decision.is_shopping:.2f} conf={decision.category_confidence:.2f} "
        f"{decision.latency_ms}ms"
        + (f" | {probs}" if probs else "")
    )
    print(f"    依据：{decision.reason}")


def main() -> int:
    args = build_parser().parse_args()
    if args.mock_router:
        os.environ["MOCK_ROUTER"] = "1"

    from shop_bot.chat import ChatBot
    from shop_bot.config import settings

    if args.probe:
        from shop_bot.jev import JevClient

        if not settings.jev_key:
            print("未配置 DASHSCOPE_API_KEY，无法探测。请先在 .env 中填写。")
            return 1
        print(f"模型：{settings.jev_model}")
        for row in JevClient(settings).probe():
            flag = "OK " if row["ok"] else "FAIL"
            print(
                f"{flag} {row['base']:<48} auth={row['auth']:<6} "
                f"status={row['status']} {row['latency_ms']}ms"
            )
            if not row["ok"]:
                print(f"     {row['detail']}")
        return 0

    if args.serve:
        import uvicorn

        uvicorn.run("shop_bot.api:app", host=args.host, port=args.port, reload=False)
        return 0

    bot = ChatBot(settings)
    print("星野商城购物助手 | 输入 /reset 清空会话，/quit 退出")
    print(
        f"jev={'已配置' if settings.jev_configured else '未配置（走规则兜底）'} "
        f"| 回复模型={settings.llm_model}"
        f"{'（未配置 key）' if not settings.llm_configured else ''}"
    )

    if args.ask:
        result = bot.chat(args.ask, args.session)
        print_decision(result.decision)
        print(f"\n{result.reply}")
        if result.tool_calls:
            print("工具：" + "、".join(call["name"] for call in result.tool_calls))
        return 0

    while True:
        try:
            text = input("\n你：").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not text:
            continue
        if text in {"/quit", "/exit", "q"}:
            break
        if text == "/reset":
            bot.reset(args.session)
            print("会话已清空")
            continue

        result = bot.chat(text, args.session)
        print_decision(result.decision)
        print(f"\n助手：{result.reply}")
        if result.tool_calls:
            print(
                "工具：" + "、".join(call["name"] for call in result.tool_calls)
                + f" | 总耗时 {result.latency_ms}ms"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
