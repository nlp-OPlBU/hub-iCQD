"""服务层：用 Jev 完成“是否购物相关 + 购物问题类型”的结构化分类。"""

from dataclasses import dataclass

from app.clients.jev_client import JevClient


# 四类购物问题（Jev 的 choice 选项名）。
SHOPPING_CATEGORIES = ("presale", "aftersale", "logistics", "return")


@dataclass(frozen=True)
class ClassificationResult:
    """一次分类的完整结果。"""

    is_shopping: bool
    shopping_probability: float
    category: str
    category_confidence: float | None


class ClassificationService:
    """业务逻辑：把用户问题交给 Jev，一次调用拿到两个判断。"""

    def __init__(self, jev_client: JevClient, threshold: float) -> None:
        self._jev = jev_client
        self._threshold = threshold

    def classify(self, question: str) -> ClassificationResult:
        """判断问题是否与购物相关，并给出售前/售后/物流/退换货类型。"""
        answers = self._jev.ask(
            state={"question": question},
            questions={
                # noul：返回 P(yes)，用于判断是否属于购物场景。
                "is_shopping": {
                    "type": "noul",
                    "instructions": "判断用户问题是否与购物相关。",
                    "criteria": {
                        "true": "商品咨询、下单、支付、配送、售后、退换货等购物场景",
                        "false": "天气、闲聊、编程、新闻等与购物无关的内容",
                    },
                },
                # choice：相关时判断具体类型；无关时选择 other 兜底。
                "category": {
                    "type": "choice",
                    "instructions": "如果问题与购物相关，判断它属于哪一类购物问题。",
                    "criteria": {
                        "presale": "售前：商品信息、价格、优惠、库存、选购建议",
                        "aftersale": "售后：商品使用、质量故障、保修、投诉",
                        "logistics": "物流：发货时间、配送进度、地址修改、运费",
                        "return": "退换货：退货、换货、退款的政策与流程",
                        "other": "与购物无关，或无法归入以上四类",
                    },
                },
            },
        )

        shopping_probability = float(answers["is_shopping"]["noul"])
        category_answer = answers.get("category", {})
        category = category_answer.get("choice", "other")

        return ClassificationResult(
            is_shopping=shopping_probability >= self._threshold,
            shopping_probability=shopping_probability,
            category=category,
            category_confidence=category_answer.get("confidence"),
        )
