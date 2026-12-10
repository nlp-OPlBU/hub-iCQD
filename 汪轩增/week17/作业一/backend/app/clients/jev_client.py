"""客户端层：封装与阿里云百炼 Jev（决策模型）的 HTTP 通信。"""

import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class JevClientError(RuntimeError):
    """Jev 调用失败时抛出的业务异常。"""


class JevClient:
    """通过 System One 兼容接口向 Jev 提问。

    Jev 只负责结构化决策，不生成自然语言回复：
    - choice：从给定选项中选择一个；
    - noul：判断“是/否”并返回 P(yes)；
    - score：返回等级索引的概率加权期望。
    """

    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        timeout: int = 30,
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url
        self._model = model
        self._timeout = timeout

    def ask(self, state: dict, questions: dict) -> dict:
        """发送一次决策请求，返回响应中的 answers。"""
        payload = {
            "model": self._model,
            "state": state,
            "questions": questions,
        }

        request = Request(
            self._base_url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            method="POST",
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
        )

        try:
            with urlopen(request, timeout=self._timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            body = error.read().decode("utf-8", errors="replace")
            raise JevClientError(
                f"Jev 请求失败（HTTP {error.code}）：{body}"
            ) from error
        except URLError as error:
            raise JevClientError(
                f"无法连接百炼服务：{error.reason}"
            ) from error

        answers = result.get("answers")
        if not isinstance(answers, dict):
            raise JevClientError("Jev 响应缺少 answers 字段。")
        return answers
