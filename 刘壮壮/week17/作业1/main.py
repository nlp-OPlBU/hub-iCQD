"""作业 1 入口：支持命令行交互式对话与 --demo 批量演示模式。"""

import argparse

from chatbot import ChatReply, ShoppingChatbot

DEMO_QUESTIONS = [
    "今天北京天气怎么样？帮我写一首诗。",
    "这款羽绒服 175cm 70kg 穿什么尺码比较合适？现在下单有满减吗？",
    "我三天前买的快递一直停在中转站不动，能帮忙催一下吗？",
    "昨天刚收到的蓝牙耳机左耳没有声音，怎么申请保修？",
    "买的衣服尺码偏小，我想走7天无理由换大一码，运费险怎么用？",
]


def print_result(question: str, result: ChatReply) -> None:
    decision = result.decision
    print(f"\n用户提问：{question}")
    print(
        f"[JEV 路由] 购物相关={decision.is_shopping} "
        f"(P={decision.is_shopping_prob:.3f}) | "
        f"类型={decision.category_label} ({decision.category})"
        + (
            f" | 置信度={decision.category_confidence:.3f}"
            if decision.category_confidence is not None
            else ""
        )
        + (
            f" | 耗时={decision.latency_ms}ms"
            if decision.latency_ms is not None
            else ""
        )
    )
    print(f"[执行模块] {result.agent_name}")
    print(f"[最终回复]\n{result.reply}")
    print("-" * 60)


def run_demo(bot: ShoppingChatbot) -> None:
    print("=== 购物多 Agent 对话机器人（Demo 批量测试模式）===")
    for question in DEMO_QUESTIONS:
        bot.reset()  # 每条演示用例独立测试路由，避免上下文干扰
        result = bot.chat(question)
        print_result(question, result)


def run_interactive(bot: ShoppingChatbot) -> None:
    print("=== 购物多 Agent 对话机器人（输入 exit 退出，输入 reset 清空历史）===")
    while True:
        try:
            user_input = input("\n请输入问题 > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n已退出。")
            break

        if not user_input:
            continue
        if user_input.lower() in {"exit", "quit", "q"}:
            print("已退出。")
            break
        if user_input.lower() == "reset":
            bot.reset()
            print("已清空对话历史。")
            continue

        result = bot.chat(user_input)
        print_result(user_input, result)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="基于阿里云云端 JEV 的购物多 Agent 对话机器人"
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="运行内置的 5 条覆盖测试（非购物、售前、物流、售后、退换货）",
    )
    args = parser.parse_args()

    bot = ShoppingChatbot()
    if args.demo:
        run_demo(bot)
    else:
        run_interactive(bot)


if __name__ == "__main__":
    main()
