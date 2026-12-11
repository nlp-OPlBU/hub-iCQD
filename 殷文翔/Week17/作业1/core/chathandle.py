import json
import os
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agents import (  # noqa: E402
    after_sales_agent,
    load_env_file,
    logistics_agent,
    pre_sales_agent,
    return_exchange_agent,
)

load_env_file(PROJECT_ROOT / ".env")

MODEL = "decision-model"
REGION = os.getenv("DASHSCOPE_REGION", "cn-beijing")


def call_decision_model(state):
    api_key = os.getenv("DASHSCOPE_API_KEY")
    if not api_key:
        raise SystemExit("请先设置环境变量 DASHSCOPE_API_KEY。")
    url = (
        "https://maas.qianwenaiapi.com/compatible-mode/v1/systemone"
    )
    # state 是交给模型判断的业务上下文，可以是字符串、对象或数组。
    payload = {
        "model": MODEL,
        "state": f"{state}",
        "questions": {
            "is_shopping": {
                "type": "noul",
                "instructions": "判断用户的提问是否与电商购物、商品咨询、订单、物流或售后服务相关。",
                "criteria": {
                    "true": "与商品选购、下单、支付、物流配送、退换货、售后维权等购物流程相关",
                    "false": "闲聊、编程、天气、百科知识等与购物完全无关的内容"
                }
            },
            "category": {
                "type": "choice",
                "instructions": "如果属于购物相关问题，将其归类到最核心的业务类型中。",
                "criteria": {
                    "pre_sales": "售前咨询：商品参数、尺码推荐、库存、价格优惠、活动规则、如何下单等未成交前的问题",
                    "logistics": "物流查询：发货时间、快递单号、配送进度、催派、修改收货地址、签收异常等",
                    "return_exchange": "退换货处理：明确提出退货、退款、换货、运费险理赔、退货地址或退款进度查询",
                    "after_sales": "售后服务：收货后的使用指导、保修维修、发票开具、补发配件、商品质量咨询（但未明确要求退换货）",
                    "other": "不属于以上四类的其他购物问题"
                }
            }
        }
    }

    # 将 Python 字典序列化为 UTF-8 JSON 字节，ensure_ascii=False 便于直观看到中文。
    request_body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = Request(
        url,
        data=request_body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
    )

    try:
        # urlopen 发送请求并返回 HTTP 响应；这里设置 30 秒超时。
        with urlopen(request, timeout=30) as response:
            result = json.loads(response.read().decode("utf-8"))
            return result
    except HTTPError as error:
        # HTTPError 也提供响应正文，通常包含服务端返回的错误信息。
        error_body = error.read().decode("utf-8", errors="replace")
        raise SystemExit(f"HTTP 请求失败（{error.code}）：{error_body}") from error
    except URLError as error:
        raise SystemExit(f"无法连接百炼服务：{error.reason}") from error

AGENT_ROUTER = {
    "pre_sales": pre_sales_agent,              # 挂载商品库、优惠券工具
    "logistics": logistics_agent,              # 挂载订单/快递查询 API
    "return_exchange": return_exchange_agent,  # 挂载退换货政策、工单创建工具
    "after_sales": after_sales_agent,          # 挂载说明书知识库、维修网点工具
}


def handle_user_query(user_query: str, history: list | None = None) -> str:
    history = history or []

    # 1. 调用决策模型
    decision = call_decision_model(state=f"历史对话：{history[-3:]}\n当前提问：{user_query}")
    answers = decision["answers"]

    # 2. 拦截非购物问题（阈值可根据业务微调，通常 0.5 ~ 0.6）
    if answers["is_shopping"]["noul"] < 0.6:
        return "抱歉，我只负责解答购物相关的问题，其他方面我不太清楚。"

    # 3. 获取分类结果与置信度
    cat_result = answers["category"]
    category = cat_result["choice"]
    confidence = cat_result["confidence"]

    # 4. 低置信度兜底（例如用户说得太模糊，触发澄清而不是盲目路由）
    if confidence < 0.7 or category == "other":
        return "请问您是想咨询商品选购（售前）、查询快递进度（物流），还是需要办理退换货或售后维修呢？"

    # 5. 分发给对应类型的专属 Agent
    target_agent = AGENT_ROUTER[category]
    return target_agent.run(user_query, history)

