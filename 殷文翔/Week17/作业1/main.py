"""电商智能客服主入口：支持命令行交互对话与多场景快速演示。"""

from __future__ import annotations

import argparse

from core.chathandle import handle_user_query

DEMO_CASES: list[tuple[str, str]] = [
    ("非购物拦截", "今天北京天气怎么样？顺便帮我写个快速排序"),
    ("售前咨询", "你们店的鹅绒羽绒服多少钱？我身高176、体重72公斤穿什么码？现在买有什么优惠券？"),
    ("物流查询", "帮我查一下订单 ORD20261207004 的快递进度，好像一直没动，能帮忙催一下吗？"),
    ("退换货处理", "订单 ORD20261125003 我想办理退货退款，原因是家里空间太小不合适，运费险怎么赔？"),
    ("售后服务", "我买的智净X8扫地机器人报错 E03 怎么办？顺便查一下上海有没有官方维修网点。"),
]


def run_demo() -> None:
    print("=" * 60)
    print("电商多分类 Agent 路由演示（决策模型 + LangChain Agents）")
    print("=" * 60)
    for title, query in DEMO_CASES:
        print(f"\n【测试场景：{title}】")
        print(f"用户：{query}")
        reply = handle_user_query(query, history=[])
        print(f"客服：{reply}")
        print("-" * 60)


def run_interactive() -> None:
    print("电商智能客服已启动（输入 exit / quit 退出）。")
    history: list[dict[str, str]] = []
    while True:
        try:
            user_input = input("\n用户：").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n已退出。")
            break

        if not user_input:
            continue
        if user_input.lower() in ("exit", "quit", "q"):
            print("感谢咨询，再见！")
            break

        reply = handle_user_query(user_input, history=history)
        print(f"客服：{reply}")
        history.append({"role": "user", "content": user_input})
        history.append({"role": "assistant", "content": reply})


def main() -> None:
    parser = argparse.ArgumentParser(description="电商分类 Agent 客服系统")
    parser.add_argument("--demo", action="store_true", help="运行内置 5 组场景的端到端演示")
    args = parser.parse_args()

    if args.demo:
        run_demo()
    else:
        run_interactive()


if __name__ == "__main__":
    main()
