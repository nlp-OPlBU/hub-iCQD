from io import BytesIO
import json
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from models.report import InterviewAdvice, InterviewAdviceOutput
from router.app import create_app
from service.session import STATE
from storage.archive import SessionArchive


QUOTE = "我用了 Redis 缓存"
ADVICE = InterviewAdvice(evidence=QUOTE, observation="没有说明缓存失效策略。", practice="用一分钟解释 TTL 和写后失效。")


class FakeVoice:
    def __init__(self, **kwargs):
        self.events = Queue()
        self.events.put({"type": "session.created"})
        self.events.put({"type": "response.output_text.done", "text": "项目里如何使用 Redis？"})
        self.events.put({"type": "conversation.item.input_audio_transcription.completed", "text": QUOTE})

    def connect(self):
        pass

    def response_header(self, name):
        return "mock"

    def session_create_event(self, config, *, instructions):
        return {"type": "session.create"}

    def send_event(self, event):
        pass

    def receive_event(self):
        return self.events.get(timeout=5)

    def close_session(self):
        self.events.put({"type": "session.closed"})

    def close(self):
        pass


def fake_jev_response(request, *, timeout):
    body = json.loads(request.data)
    answers = {}
    for name, question in body["questions"].items():
        if question["type"] == "choice":
            answers[name] = {"type": "choice", "choice": "answered", "confidence": 0.92}
        else:
            answers[name] = {"type": "score", "score": 3.2, "confidence": 0.94}
    return BytesIO(json.dumps({"answers": answers, "model": "decision-model"}).encode())


class InterviewTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.enterContext(patch("storage.archive.ARCHIVE_ROOT", Path(directory)))
        self.enterContext(patch("agent.realtime_interviewer.DoubaoSeeduplexClient", FakeVoice))
        self.enterContext(patch("agent.realtime_interviewer.MINUTE_SCORE_INTERVAL_SECONDS", 1))
        self.enterContext(patch("agent.minute_scoring.JEV_URL", "https://example.invalid/systemone"))
        self.enterContext(patch("service.evaluation.JEV_URL", "https://example.invalid/systemone"))
        self.enterContext(patch("agent.minute_scoring.JEV_MODEL", "decision-model"))
        self.enterContext(patch("service.evaluation.JEV_MODEL", "decision-model"))
        self.enterContext(patch("agent.minute_scoring.jev_api_key", return_value="mock-key"))
        self.enterContext(patch("service.evaluation.jev_api_key", return_value="mock-key"))
        self.client = self.enterContext(TestClient(create_app()))

    def start_session(self):
        response = self.client.post("/api/session", json={
            "api_key": "mock-voice-only",
            "topic": "Python 后端开发",
            "questions": ["项目里如何使用 Redis？"],
        })
        self.assertEqual(response.status_code, 200, response.text)
        sid = response.json()["session_id"]
        session = STATE.get(sid)
        self.assertIsNotNone(session)
        self.addCleanup(self.finish, sid, session)
        return sid, session, SessionArchive(sid)

    def finish(self, sid, session):
        if not session.closed.is_set():
            self.client.post("/api/close", json={"session_id": sid})
        session.thread.join(timeout=3)
        self.assertFalse(session.thread.is_alive())

    def wait_for_count(self, archive, count):
        deadline = monotonic() + 4
        while monotonic() < deadline:
            rows = archive.read_jsonl("minute_scores.jsonl")
            if len(rows) >= count:
                return rows
            sleep(0.02)
        self.fail("未收到预期的阶段记录")

    def test_live_scores_sse_final_report_history_and_cached_advice(self):
        with patch("agent.base.jev_client.urllib.request.urlopen", side_effect=fake_jev_response) as jev, patch(
            "service.evaluation.LLMClient.run_structured",
            return_value=InterviewAdviceOutput(suggestions=[
                ADVICE, ADVICE.model_copy(update={"evidence": "这句话不存在"}),
            ]),
        ) as model:
            sid, session, archive = self.start_session()
            active = self.client.post("/api/extract", json={"session_id": sid})
            self.assertEqual(active.status_code, 400)

            rows = self.wait_for_count(archive, 2)
            self.assertEqual([row["elapsed_seconds"] for row in rows], [1, 2])
            self.assertEqual(rows[0]["score"], 80.0)
            self.assertEqual(rows[1]["status"], "insufficient_evidence")
            self.assertEqual(jev.call_count, 1)

            self.finish(sid, session)
            events_response = self.client.get("/api/events", params={"session_id": sid})
            events = [json.loads(line[6:]) for line in events_response.text.splitlines() if line.startswith("data: ")]
            self.assertEqual([msg["elapsed_seconds"] for msg in events if msg["type"] == "local.minute_score"], [1, 2])
            self.assertEqual(events[-1]["type"], "local.closed")

            report = self.client.post("/api/extract", json={"session_id": sid}).json()["answers"]
            self.assertEqual(report["overall_score"], 80.0)
            self.assertEqual(report["minute_scores"][0]["score"], 80.0)
            self.assertEqual(report["advice_status"], "ready")
            self.assertEqual(report["advice"], [ADVICE.model_dump()])
            self.assertIn(QUOTE, archive.read_text("summary.md"))
            history = self.client.get(f"/api/history/{sid}").json()
            self.assertEqual(history["report"]["advice"], [ADVICE.model_dump()])
            self.assertEqual(
                self.client.post("/api/extract", json={"session_id": sid}).json()["answers"], report,
            )
            self.assertEqual(model.call_count, 1)

    def test_inflight_score_is_discarded_on_close_and_coach_can_retry(self):
        request_started, allow_response = Event(), Event()

        def blocked_response(request, *, timeout):
            request_started.set()
            if not allow_response.wait(timeout=4):
                raise TimeoutError
            return fake_jev_response(request, timeout=timeout)

        with patch("agent.base.jev_client.urllib.request.urlopen", side_effect=blocked_response):
            sid, session, archive = self.start_session()
            try:
                self.assertTrue(request_started.wait(timeout=4))
                self.finish(sid, session)
            finally:
                allow_response.set()
            session._minute_thread.join(timeout=3)
            self.assertFalse(session._minute_thread.is_alive())
            self.assertEqual(archive.read_jsonl("minute_scores.jsonl"), [])

        with patch("agent.base.jev_client.urllib.request.urlopen", side_effect=fake_jev_response) as jev, patch(
            "service.evaluation.LLMClient.run_structured",
            side_effect=[TimeoutError, InterviewAdviceOutput(suggestions=[ADVICE])],
        ):
            first = self.client.post("/api/extract", json={"session_id": sid}).json()["answers"]
            second = self.client.post("/api/extract", json={"session_id": sid}).json()["answers"]
            self.assertEqual(first["overall_score"], 80.0)
            self.assertEqual(first["advice_status"], "unavailable")
            self.assertEqual(second["advice_status"], "ready")
            self.assertEqual(second["overall_score"], first["overall_score"])
            self.assertEqual(jev.call_count, 2)  # 逐题状态和总评只运行一轮。


if __name__ == "__main__":
    unittest.main()
