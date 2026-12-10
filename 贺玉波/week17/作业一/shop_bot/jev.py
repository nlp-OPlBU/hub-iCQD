"""jev 决策模型客户端（千问AI平台 / compatible-mode/v1/systemone）。

一次前向同时回答两个 typed 问题：
- is_shopping (noul)：这句话是否与购物相关；
- category    (choice)：属于 售前 / 售后 / 物流 / 退换货 中的哪一类。

模型不生成文本，只返回概率分布与置信度，因此路由延迟与输出长度无关。
本模块只负责「问 + 解析 + 重试 + 端点探测」，阈值判断在 router.py。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Iterable

import requests

from .config import JEV_CANDIDATE_BASES, JEV_ENDPOINT_PATH, Settings

CATEGORIES = (
    "presale",
    "promotion",
    "payment",
    "logistics",
    "aftersale",
    "returns",
    "account",
    "complaint",
)

QUESTIONS: dict[str, dict[str, Any]] = {
    "is_shopping": {
        "type": "noul",
        "instructions": (
            "这句话是否与购物相关？包括商品咨询、优惠活动、下单支付、发票、"
            "物流配送、安装使用、售后维修、退换货、会员账户、投诉建议等。"
            "闲聊、打招呼、常识问答、编程、时事新闻等一律为否。"
        ),
    },
    "category": {
        "type": "choice",
        "instructions": "如果这句话是购物问题，它属于哪个环节？只选一个最贴近的。",
        "criteria": {
            "presale": "购买前的商品咨询：选型推荐、参数对比、库存、单价；不涉及优惠规则",
            "promotion": "优惠规则：优惠券领取与叠加、满减活动、学生价、大促规则、以旧换新",
            "payment": "支付与发票：支付失败、重复扣款、支付方式、开具或更换发票",
            "logistics": "配送环节：发货时间、运单轨迹、时效、改地址、签收异常",
            "aftersale": "购买后的使用问题：故障、安装、保修、维修、质量问题",
            "returns": "退货、换货、退款、价保、七天无理由等逆向流程",
            "account": "账户与会员：登录、验证码、绑定手机、收货地址簿、会员等级、积分",
            "complaint": "投诉与建议：服务态度、体验不满、举报、产品建议",
        },
    },
}


class JevError(RuntimeError):
    """jev 不可用（无 key、网络、限流、响应异常）。"""


@dataclass
class JevResult:
    is_shopping: float
    category: str | None
    category_confidence: float
    probabilities: dict[str, float]
    latency_ms: float
    endpoint: str
    model: str
    raw: dict[str, Any] = field(default_factory=dict)


def _as_float(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return None
    return None


def _noul_probability(block: dict[str, Any]) -> float | None:
    """noul 的取值即「是」的概率；兼容直接给概率表或布尔字段的返回。"""

    value = _as_float(block.get("noul"))
    if value is not None:
        return value
    value = _as_float(block.get("probability"))
    if value is not None:
        return value
    probabilities = block.get("probabilities")
    if isinstance(probabilities, dict):
        for key in ("yes", "true", "是", "1"):
            value = _as_float(probabilities.get(key))
            if value is not None:
                return value
        values = [_as_float(v) for v in probabilities.values()]
        values = [v for v in values if v is not None]
        if values:
            return max(values)
    return None


class JevClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._base_url = settings.jev_base_url
        self._auth_style = "bearer"
        self._session = requests.Session()

    # ---------------- 公共接口 ----------------

    def decide(
        self, text: str, history: Iterable[dict[str, str]] = ()
    ) -> JevResult:
        if not self.settings.jev_key:
            raise JevError("未配置 DASHSCOPE_API_KEY")

        payload = {
            "model": self.settings.jev_model,
            "state": self._build_state(text, history),
            "questions": QUESTIONS,
        }
        started = time.perf_counter()
        data, endpoint = self._post(payload)
        latency = (time.perf_counter() - started) * 1000
        return self._parse(data, endpoint, latency)

    def probe(self) -> list[dict[str, Any]]:
        """依次尝试已知接入域名与两种鉴权写法，返回每个组合的探测结果。"""

        results: list[dict[str, Any]] = []
        bases = [self._base_url] if self._base_url else list(JEV_CANDIDATE_BASES)
        for base in bases:
            for style in ("bearer", "raw"):
                url = self._endpoint(base)
                started = time.perf_counter()
                try:
                    resp = self._session.post(
                        url,
                        headers=self._headers(style),
                        json={
                            "model": self.settings.jev_model,
                            "state": {"content": "这个键盘还有货吗"},
                            "questions": {"is_shopping": QUESTIONS["is_shopping"]},
                        },
                        timeout=self.settings.jev_timeout,
                    )
                except requests.RequestException as exc:
                    results.append(
                        {
                            "base": base,
                            "auth": style,
                            "ok": False,
                            "status": None,
                            "detail": str(exc)[:160],
                            "latency_ms": round(
                                (time.perf_counter() - started) * 1000, 1
                            ),
                        }
                    )
                    continue

                ok = resp.status_code == 200
                results.append(
                    {
                        "base": base,
                        "auth": style,
                        "ok": ok,
                        "status": resp.status_code,
                        "detail": resp.text[:160].replace("\n", " "),
                        "latency_ms": round(
                            (time.perf_counter() - started) * 1000, 1
                        ),
                    }
                )
                if ok:
                    # 探测成功后固定该组合，后续调用不再重复尝试
                    self._base_url = base
                    self._auth_style = style
                    return results
        return results

    # ---------------- 内部实现 ----------------

    def _endpoint(self, base: str) -> str:
        base = base.rstrip("/")
        if base.endswith("/systemone"):
            return base
        if "/compatible-mode" in base:
            return f"{base}/v1/systemone"
        return f"{base}{JEV_ENDPOINT_PATH}"

    def _headers(self, style: str) -> dict[str, str]:
        token = self.settings.jev_key
        authorization = f"Bearer {token}" if style == "bearer" else token
        return {
            "Authorization": authorization,
            "Content-Type": "application/json",
        }

    def _build_state(
        self, text: str, history: Iterable[dict[str, str]]
    ) -> dict[str, Any]:
        recent = [
            {"role": item.get("role", "user"), "content": item.get("content", "")}
            for item in history
            if item.get("content")
        ][-self.settings.max_history_messages :]
        return {
            "channel": "ecommerce_qa_bot",
            "history": recent,
            "content": text,
        }

    def _post(self, payload: dict[str, Any]) -> tuple[dict[str, Any], str]:
        if not self._base_url:
            self.probe()
            if not self._base_url:
                raise JevError("所有候选接入域名均不可用，请检查 JEV_BASE_URL 与网络")

        models = [self.settings.jev_model]
        alt = (
            "decision-model-preview"
            if self.settings.jev_model == "decision-model"
            else "decision-model"
        )
        models.append(alt)

        last_error = ""
        for model in models:
            body = dict(payload, model=model)
            for attempt in range(self.settings.jev_retries + 1):
                try:
                    resp = self._session.post(
                        self._endpoint(self._base_url),
                        headers=self._headers(self._auth_style),
                        json=body,
                        timeout=self.settings.jev_timeout,
                    )
                except requests.RequestException as exc:
                    last_error = f"网络错误：{exc}"
                    time.sleep(0.6 * (2**attempt))
                    continue

                if resp.status_code == 200:
                    try:
                        return resp.json(), self._endpoint(self._base_url)
                    except ValueError as exc:
                        raise JevError(f"响应不是 JSON：{exc}") from exc

                last_error = f"HTTP {resp.status_code}: {resp.text[:200]}"
                if resp.status_code in (400, 404):
                    break  # 可能是模型名不对，换下一个候选
                if resp.status_code in (429, 500, 502, 503, 504):
                    time.sleep(0.6 * (2**attempt))
                    continue
                raise JevError(last_error)

        raise JevError(f"jev 调用失败：{last_error}")

    def _parse(
        self, data: dict[str, Any], endpoint: str, latency_ms: float
    ) -> JevResult:
        answers = data.get("answers")
        if not isinstance(answers, dict):
            raise JevError(f"响应缺少 answers：{str(data)[:200]}")

        shopping_block = answers.get("is_shopping") or {}
        is_shopping = _noul_probability(shopping_block)
        if is_shopping is None:
            raise JevError(f"is_shopping 无法解析：{shopping_block}")

        category_block = answers.get("category") or {}
        probabilities = {
            key: float(value)
            for key, value in (category_block.get("probabilities") or {}).items()
            if _as_float(value) is not None
        }
        choice = category_block.get("choice")
        if choice not in CATEGORIES:
            # 模型可能返回自定义 key，退化到概率表里取最大项
            if probabilities:
                choice = max(probabilities, key=probabilities.get)
            else:
                choice = None
        confidence = _as_float(category_block.get("confidence"))
        if confidence is None:
            confidence = probabilities.get(choice, 0.0) if choice else 0.0

        return JevResult(
            is_shopping=is_shopping,
            category=choice if choice in CATEGORIES else None,
            category_confidence=confidence,
            probabilities=probabilities,
            latency_ms=round(
                float(data.get("latency_ms") or latency_ms), 1
            ),
            endpoint=endpoint,
            model=str(data.get("model") or self.settings.jev_model),
            raw=data,
        )
