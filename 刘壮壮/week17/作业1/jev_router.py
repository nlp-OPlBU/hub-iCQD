"""基于阿里云百炼云端 JEV 决策模型的购物意图路由器。"""

from dataclasses import dataclass, field
import json
from typing import Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from config import (
    CATEGORY_LABELS,
    JEV_MODEL,
    JEV_TIMEOUT_SECONDS,
    JEV_URL,
    SHOPPING_THRESHOLD,
    get_dashscope_api_key,
)

VALID_SHOPPING_CATEGORIES = ("pre_sale", "after_sale", "logistics", "return_exchange")


@dataclass
class RouteDecision:
    """JEV 单次决策返回的结构化路由结果。"""

    is_shopping: bool
    is_shopping_prob: float
    category: str
    category_label: str
    category_confidence: Optional[float] = None
    probabilities: dict[str, float] = field(default_factory=dict)
    request_id: str = ""
    latency_ms: Optional[int] = None


class JEVShoppingRouter:
    """调用阿里云云端 JEV API，一次请求完成购物相关性判断与四分类。"""

    def __init__(
        self,
        api_key: Optional[str] = None,
        url: str = JEV_URL,
        model: str = JEV_MODEL,
        threshold: float = SHOPPING_THRESHOLD,
        timeout: int = JEV_TIMEOUT_SECONDS,
    ) -> None:
        self.api_key = api_key or get_dashscope_api_key()
        self.url = url
        self.model = model
        self.threshold = threshold
        self.timeout = timeout

    def route(
        self,
        user_message: str,
        recent_history: Optional[list[dict[str, str]]] = None,
    ) -> RouteDecision:
        """发送 JEV 决策请求，返回是否购物相关以及具体业务分类。"""
        state: dict = {"user_message": user_message}
        if recent_history:
            state["recent_history"] = recent_history

        payload = {
            "model": self.model,
            "state": state,
            "questions": {
                "is_shopping": {
                    "type": "noul",
                    "instructions": "判断用户当前提问是否与电商购物场景相关。",
                    "criteria": {
                        "true": (
                            "涉及商品咨询、尺码参数、价格优惠、下单支付、发货物流、"
                            "快递签收、售后维修、产品质量、发票、退货、换货、退款等电商购物诉求"
                        ),
                        "false": (
                            "与电商购物无关的闲聊、天气、编程、数学、百科、新闻、情感或其他非购物话题"
                        ),
                    },
                },
                "category": {
                    "type": "choice",
                    "instructions": "如果属于购物相关提问，判断它最主要归属的购物业务类型。",
                    "criteria": {
                        "pre_sale": (
                            "售前咨询：商品参数、尺码规格、材质对比、库存、优惠活动、券后价、下单前咨询与选购建议"
                        ),
                        "after_sale": (
                            "售后支持：已购买商品的质量故障、保修维修、使用指导、少件破损理赔、补开发票等"
                        ),
                        "logistics": (
                            "物流配送：发货时间、快递单号、物流进度、催件、修改收货地址、快递滞留或丢件"
                        ),
                        "return_exchange": (
                            "退换货处理：7天无理由退货、尺码/颜色换货、退货流程与地址、运费险、退货退款进度"
                        ),
                        "other": "不属于上述四类购物问题的其他话题或与购物完全无关的问题",
                    },
                },
            },
        }

        request = Request(
            self.url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            method="POST",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
        )

        try:
            with urlopen(request, timeout=self.timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            body = error.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"JEV 决策请求失败（HTTP {error.code}）：{body}") from error
        except URLError as error:
            raise RuntimeError(f"无法连接阿里云百炼 JEV 服务：{error.reason}") from error

        answers = result.get("answers", {})
        is_shopping_prob = float(answers.get("is_shopping", {}).get("noul", 0.0))
        category_info = answers.get("category", {})
        raw_category = str(category_info.get("choice", "other"))

        is_shopping = (
            is_shopping_prob >= self.threshold
            and raw_category in VALID_SHOPPING_CATEGORIES
        )
        final_category = raw_category if is_shopping else "other"

        return RouteDecision(
            is_shopping=is_shopping,
            is_shopping_prob=is_shopping_prob,
            category=final_category,
            category_label=CATEGORY_LABELS.get(final_category, final_category),
            category_confidence=category_info.get("confidence"),
            probabilities=category_info.get("probabilities") or {},
            request_id=str(result.get("request_id", "")),
            latency_ms=result.get("latency_ms"),
        )
