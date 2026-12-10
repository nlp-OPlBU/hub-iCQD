"""FastAPI 接口测试，使用假 workflow，不访问真实模型。"""

from __future__ import annotations

from fastapi.testclient import TestClient

from shopping_bot.jev import JevAPIError
from shopping_bot.llm import LLMNotConfiguredError
from shopping_bot.schemas import ChatResponse
from server import create_app


class FakeWorkflow:
    def __init__(self, result: ChatResponse | None = None, error: Exception | None = None):
        self.result = result
        self.error = error
        self.messages: list[str] = []
        self.closed = False

    async def run(self, message: str) -> ChatResponse:
        self.messages.append(message)
        if self.error is not None:
            raise self.error
        assert self.result is not None
        return self.result

    async def aclose(self) -> None:
        self.closed = True


def make_response() -> ChatResponse:
    return ChatResponse(
        reply="请提供订单号，我帮你确认物流进度。",
        is_shopping=True,
        shopping_probability=0.95,
        category="logistics",
        category_label="物流查询",
        confidence=0.9,
        probabilities={"logistics": 0.9},
        agent="物流查询 Agent",
        request_id="req-api",
    )


def make_client(workflow: FakeWorkflow) -> TestClient:
    return TestClient(create_app(workflow_factory=lambda: workflow))


def test_health():
    fake = FakeWorkflow(result=make_response())
    with make_client(fake) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "configured" in data
    assert data["jev_model"]


def test_chat_success():
    fake = FakeWorkflow(result=make_response())
    with make_client(fake) as client:
        response = client.post("/api/chat", json={"message": "我的快递到哪了"})

    assert response.status_code == 200
    data = response.json()
    assert data["category"] == "logistics"
    assert data["is_shopping"] is True
    assert fake.messages == ["我的快递到哪了"]


def test_chat_missing_key_returns_503():
    fake = FakeWorkflow(error=LLMNotConfiguredError("未配置 DASHSCOPE_API_KEY"))
    with make_client(fake) as client:
        response = client.post("/api/chat", json={"message": "我的快递到哪了"})

    assert response.status_code == 503
    assert "DASHSCOPE_API_KEY" in response.json()["detail"]


def test_chat_jev_failure_returns_502():
    fake = FakeWorkflow(error=JevAPIError(500, "boom"))
    with make_client(fake) as client:
        response = client.post("/api/chat", json={"message": "我的快递到哪了"})

    assert response.status_code == 502


def test_blank_message_returns_422():
    fake = FakeWorkflow(result=make_response())
    with make_client(fake) as client:
        response = client.post("/api/chat", json={"message": "   "})

    assert response.status_code == 422
    assert fake.messages == []
