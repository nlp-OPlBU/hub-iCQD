"""FastAPI verification of the P1 backend with mocked provider traffic."""
import json
import queue
import tempfile
import threading
import time
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from api.doubao import DoubaoSeeduplexClient
from models import JEVInterviewState, JEVResponse
from router.app import create_app
from service.session import STATE
from storage.archive import SessionArchive


class MockDoubao(DoubaoSeeduplexClient):
    def __init__(self, *, api_key, connect_id):
        self.incoming = queue.Queue()
        self.sent = []

    def connect(self):
        pass

    def response_header(self, name):
        return ""

    def receive_event(self):
        return self.incoming.get(timeout=5)

    def send_event(self, event):
        self.sent.append(event)
        if event.type == "session.create":
            self.upstream("session.created")
        elif event.type == "response.create":
            self.upstream("response.done")
        elif event.type == "session.close":
            self.upstream("session.closed")

    def close(self):
        pass

    def upstream(self, kind, **payload):
        self.incoming.put({"type": kind, **payload})


class MockJEV:
    def __init__(self):
        self.started = threading.Event()
        self.release = threading.Event()
        self.release.set()
        self.requests = []
        self.user_texts = []
        self.active = 0
        self.peak = 0
        self.lock = threading.Lock()

    def request(self, *, state, questions, api_key):
        state = JEVInterviewState.model_validate(state)
        kind = next(iter(questions.values())).type
        with self.lock:
            self.requests.append(kind)
            self.active += 1
            self.peak = max(self.peak, self.active)
            if kind == "choice":
                self.user_texts.append([item.text for item in state.transcript if item.role == "user"])
        try:
            if kind == "choice":
                self.started.set()
                if not self.release.wait(4):
                    return None, "Mock timed out"
                statuses = {
                    "q1": "answered", "q2": "partial", "q3": "insufficient_evidence",
                    "q4": "unanswered", "q5": "not_asked",
                }
                answers = {key: {"type": "choice", "choice": statuses[key]} for key in questions}
            else:
                answers = {key: {"type": "score", "score": 3 if key != "overall" else 4} for key in questions}
            return JEVResponse(answers=answers, latency_ms=8), ""
        finally:
            with self.lock:
                self.active -= 1


def question(text, point):
    return {"question": text, "category": "technical", "focus": "Focus", "expected_points": [point]}


class P1BackendTest(unittest.TestCase):
    def setUp(self):
        self.j = MockJEV()
        self.sessions = []
        mocks = ExitStack()
        self.addCleanup(mocks.close)
        tmp = mocks.enter_context(tempfile.TemporaryDirectory())
        for target, value in {
            "storage.archive.ARCHIVE_ROOT": Path(tmp),
            "router.app.access_sign": lambda: "",
            "service.session_creation.env_api_key": lambda: "mock-doubao",
            "agent.realtime_interviewer.DoubaoSeeduplexClient": MockDoubao,
            "agent.realtime_interviewer.AUDIO_IDLE_SECONDS": 10,
            "agent.live_evaluator.LIVE_EVAL_MIN_INTERVAL_SECONDS": 30,
            "agent.live_evaluator.LIVE_EVAL_FALLBACK_SECONDS": 60,
            "agent.live_evaluator.LIVE_EVAL_MIN_NEW_CHARS": 20,
            "agent.live_evaluator.jev_api_key": lambda: "mock-jev",
            "service.evaluation.jev_api_key": lambda: "mock-jev",
            "agent.base.jev_client.JEVClient.request": self.j.request,
        }.items():
            mocks.enter_context(patch(target, value))
        self.http = mocks.enter_context(TestClient(create_app()))
        self.addCleanup(self._clean_sessions)

    def _clean_sessions(self):
        self.j.release.set()
        for session in self.sessions:
            session.close("test_cleanup")
            session.thread.join(timeout=3)
            if session.live_evaluator:
                session.live_evaluator._thread.join(timeout=3)
            STATE.release(session.id, session)

    def _wait_for(self, predicate):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            result = predicate()
            if result:
                return result
            time.sleep(0.01)
        self.fail("Timed out waiting for a background session result")

    def _session(self, **payload):
        response = self.http.post("/api/session", json=payload)
        self.assertEqual(response.status_code, 200, response.text)
        session = STATE.get(response.json()["session_id"])
        self.sessions.append(session)
        self.assertTrue(session.ready.wait(2))
        return session

    def _close_and_read_sse(self, session):
        result = self.http.post("/api/close", json={"session_id": session.id})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertTrue(session.closed.wait(2))
        session.thread.join(timeout=3)
        self.assertFalse(session.thread.is_alive())
        response = self.http.get("/api/events", params={"session_id": session.id})
        self.assertEqual(response.status_code, 200, response.text)
        events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
        self.assertEqual(events[-1]["type"], "local.closed")
        return events

    def _live_records(self, session):
        return session.archive.read_jsonl("live_evaluations.jsonl")

    def _wait_for_live_events(self, session, count=1):
        def queued():
            with session.events.mutex:
                return sum(item["type"] == "local.live_evaluation" for item in session.events.queue) == count

        self._wait_for(queued)

    def _voice_text(self, session, text):
        session.client.upstream("conversation.item.input_audio_transcription.completed", text=text)

    def test_turn_evaluation_coalesces_and_uses_latest_transcript(self):
        self.j.release.clear()
        questions = [question(f"Question {i}", f"Private reference {i}") for i in range(1, 6)]
        session = self._session(questions=questions)
        instructions = session.client.sent[0].session.instructions
        self.assertNotIn("Private reference", instructions)
        self._voice_text(session, "Short")
        session.client.upstream("response.done")
        session.client.upstream("response.output_text.done", text="Next question")
        self._wait_for(lambda: len(session.transcript_snapshot()) == 2)
        self.assertFalse(self.j.started.is_set())

        first = "I designed a cache with explicit expiration."
        self._voice_text(session, first)
        session.client.upstream("response.done")
        self.assertTrue(self.j.started.wait(2))

        # A blocked JEV call still allows Doubao to record speech and process response.done.
        self._voice_text(session, "Yes")
        self._voice_text(session, "Aha")
        session.client.upstream("response.done")
        session.client.upstream("response.output_text.done", text="Tell me more")
        self._wait_for(lambda: len(session.transcript_snapshot()) == 6)
        self.assertEqual(self.j.requests, ["choice"])
        self.j.release.set()

        self._wait_for_live_events(session, 2)
        records = self._live_records(session)
        # More eligible characters arrive during the cooldown after the second evaluation.
        self._voice_text(session, "This answer exceeds the minimum character threshold.")
        session.client.upstream("response.done")
        session.client.upstream("response.output_text.done", text="Moving on")
        self._wait_for(lambda: len(session.transcript_snapshot()) == 8)
        events = self._close_and_read_sse(session)
        emitted = [item["evaluation"] for item in events if item["type"] == "local.live_evaluation"]
        self.assertEqual(emitted, [item["evaluation"] for item in records])
        self.assertEqual([item["sequence"] for item in emitted], [1, 2])
        self.assertEqual([item["trigger"] for item in emitted], ["turn", "turn"])
        self.assertEqual([item["turn_count"] for item in emitted], [3, 6])
        self.assertEqual([item["answer"] for item in records], [first, "Aha"])
        self.assertEqual(self.j.user_texts, [["Short", first], ["Short", first, "Yes", "Aha"]])
        self.assertEqual(self.j.requests, ["choice", "score", "choice", "score"])
        self.assertEqual(self.j.peak, 1)
        for snapshot in emitted:
            self.assertEqual(snapshot["covered_count"], 3)
            self.assertEqual(snapshot["total_questions"], 5)
            self.assertEqual(snapshot["overall_score"], 75)
            self.assertEqual(snapshot["latency_ms"], 16)
            self.assertTrue(snapshot["jev_available"])
        session.live_evaluator._thread.join(timeout=2)
        self.assertFalse(session.live_evaluator._thread.is_alive())

    def test_interval_evaluates_without_response_done(self):
        fake_clock = SimpleNamespace(now=100.0)
        with patch("agent.live_evaluator.time", SimpleNamespace(monotonic=lambda: fake_clock.now)):
            session = self._session(questions=["Cache design"])
            self._voice_text(session, "An answer waiting for a model response.")
            self._wait_for(session.transcript_snapshot)
            self.assertFalse(self.j.started.is_set())
            fake_clock.now += 61
            self._wait_for_live_events(session)
            events = self._close_and_read_sse(session)
        snapshots = [item["evaluation"] for item in events if item["type"] == "local.live_evaluation"]
        self.assertEqual(len(snapshots), 1)
        self.assertEqual(snapshots[0]["trigger"], "interval")
        self.assertEqual(snapshots[0]["turn_count"], 1)

    def test_close_during_jev_discards_result_and_skips_later_batches(self):
        self.j.release.clear()
        session = self._session(questions=["Cache design"])
        self._voice_text(session, "I chose a policy to expire stale entries.")
        session.client.upstream("response.done")
        self.assertTrue(self.j.started.wait(2))
        self._voice_text(session, "One more detail after JEV started.")
        self._wait_for(lambda: len(session.transcript_snapshot()) == 2)
        events = self._close_and_read_sse(session)
        self.assertTrue(session.live_evaluator._thread.is_alive())
        self.j.release.set()
        session.live_evaluator._thread.join(timeout=2)
        self.assertFalse(session.live_evaluator._thread.is_alive())
        self.assertEqual(self.j.requests, ["choice"])
        self.assertEqual(self._live_records(session), [])
        self.assertNotIn("local.live_evaluation", [event["type"] for event in events])

    def test_coaching_uses_archived_review_and_saves_source_id(self):
        source = SessionArchive.create(metadata={"status": "completed", "title": "Platform engineer"})
        source.write_text("job_description.txt", "Source JD about building platforms")
        source.write_text("resume.txt", "Source résumé about maintaining storage")
        source.write_json("session_config.json", {
            "questions": [question(f"Weak question {i}", f"Archived point {i}") for i in range(1, 6)],
        })
        source.write_json("report.json", {
            "overall_score": 63.5,
            "dimension_scores": [
                {"dimension": "High dimension", "score": 85},
                {"dimension": "Second-lowest dimension", "score": 47},
                {"dimension": "Lowest dimension", "score": 22},
            ],
            "question_results": [
                {"question": "Weak question 5", "status": "unanswered"},
                {"question": "Weak question 4", "status": "partial", "score": 80},
                {"question": "Weak question 3", "status": "answered", "score": 70},
                {"question": "Weak question 2", "status": "insufficient_evidence", "score": 45},
                {"question": "Weak question 1", "status": "partial", "score": 12, "missing_points": ["Missing metric"]},
                {"question": "Strong question", "status": "answered", "score": 75},
            ],
            "improvements": ["Use a measurement"],
            "next_steps": ["Practice the trade-off"],
        })
        session = self._session(
            session_mode="coaching", source_interview_id=f" {source.id} ", coaching_focus_summary="Practice cache sizing",
        )
        self.assertIsNone(session.live_evaluator)
        spoken = self._wait_for(lambda: [event.text for event in session.client.sent if event.type == "speech_text_buffer.commit"])
        self.assertIn("复盘", spoken[0])
        self.assertIn("薄弱点", spoken[0])
        prompt = session.client.sent[0].session.instructions
        for text in (
            "63.5/100", "Lowest dimension", "Second-lowest dimension", "Missing metric",
            "Archived point 1", "Archived point 2", "Use a measurement", "Practice the trade-off",
            "Practice cache sizing", "Source JD about building platforms", "Source résumé about maintaining storage",
            "Platform engineer", "不编造",
        ):
            self.assertIn(text, prompt)
        expected_order = [prompt.index(f"Weak question {i}") for i in range(1, 5)]
        self.assertEqual(expected_order, sorted(expected_order))
        for excluded in ("High dimension", "Strong question", "Weak question 5", "Archived point 5"):
            self.assertNotIn(excluded, prompt)
        self.assertEqual(session.archive.read_text("job_description.txt"), source.read_text("job_description.txt"))
        self.assertEqual(session.archive.read_text("resume.txt"), source.read_text("resume.txt"))
        for filename in ("metadata.json", "session_config.json"):
            self.assertEqual(session.archive.read_json(filename)["source_interview_id"], source.id)
        self.assertEqual(session.config.source_interview_id, source.id)
        self.assertEqual(self.j.requests, [])

    def test_coaching_preserves_explicit_context_and_rejects_bad_source_ids(self):
        for invalid_source in ("../outside", "0" * 32):
            with self.subTest(source=invalid_source):
                response = self.http.post("/api/session", json={"session_mode": "coaching", "source_interview_id": invalid_source})
                self.assertEqual(response.status_code, 400)
        source = SessionArchive.create(metadata={"title": "Old title"})
        source.write_text("job_description.txt", "Old JD")
        source.write_text("resume.txt", "Old résumé")
        session = self._session(
            session_mode="coaching", source_interview_id=source.id, title="New title",
            job_description="New JD", resume="New résumé", opening="Custom opening",
        )
        self.assertEqual(session.config.opening, "Custom opening")
        self.assertIn("New title", session.config.title)
        self.assertEqual(session.archive.read_text("job_description.txt"), "New JD")
        self.assertEqual(session.archive.read_text("resume.txt"), "New résumé")
        self.assertNotIn("Old JD", session.config.instructions)

    def test_post_text_records_code_refreshes_idle_and_notifies_evaluator(self):
        session = self._session(questions=["Cache design"])
        session.last_audio_at = time.time() - 5
        before = session.last_audio_at
        text = "def add(left, right):\n    return left + right"
        result = self.http.post("/api/text", json={"session_id": session.id, "text": text})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertGreater(session.last_audio_at, before + 4)
        archive = session.archive.read_json("transcript.json")
        self.assertEqual(len(archive), 1)
        self.assertEqual((archive[0]["role"], archive[0]["text"]), ("user", text))
        self.assertTrue(archive[0]["ts"])
        self._wait_for_live_events(session)
        events = self._close_and_read_sse(session)
        self.assertIn("local.live_evaluation", [item["type"] for item in events])

    def test_live_snapshot_does_not_replace_cached_final_evaluation(self):
        session = self._session(questions=["Cache design"])
        self._voice_text(session, "A candidate answer with enough characters.")
        session.client.upstream("response.done")
        self._wait_for_live_events(session)
        self._close_and_read_sse(session)
        self.assertIsNone(session.archive.read_json("report.json"))

        payload = {"session_id": session.id}
        first = self.http.post("/api/extract", json=payload)
        second = self.http.post("/api/extract", json=payload)
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(second.status_code, 200, second.text)
        self.assertEqual(first.json(), second.json())
        self.assertEqual(first.json()["answers"]["overall_score"], 75)
        self.assertEqual(self.j.requests, ["choice", "score", "choice", "score"])
        self.assertIsNotNone(session.archive.read_json("report.json"))

    def test_live_evaluation_can_be_disabled_or_omitted_without_questions(self):
        for payload in ({"questions": ["Cache design"], "enable_live_evaluation": False}, {}):
            with self.subTest(payload=payload):
                session = self._session(**payload)
                self.assertIsNone(session.live_evaluator)
                self._voice_text(session, "A candidate answer with enough characters.")
                session.client.upstream("response.done")
                self._wait_for(session.transcript_snapshot)
                events = self._close_and_read_sse(session)
                self.assertNotIn("local.live_evaluation", [item["type"] for item in events])
        self.assertEqual(self.j.requests, [])

    def test_jev_outage_emits_unavailable_snapshot(self):
        def unavailable(self, *, state, questions, api_key):
            return None, f"Provider unavailable ({api_key})"

        with patch("agent.base.jev_client.JEVClient.request", unavailable):
            session = self._session(questions=["Cache design"])
            self._voice_text(session, "I chose a policy to expire stale entries.")
            session.client.upstream("response.done")
            self._wait_for_live_events(session)
            self._close_and_read_sse(session)
        snapshot = self._live_records(session)[0]["evaluation"]
        self.assertFalse(snapshot["jev_available"])
        self.assertIsNone(snapshot["overall_score"])
        self.assertEqual(snapshot["question_results"][0]["status"], "unknown")
        self.assertIn("Provider unavailable", snapshot["jev_error"])
        self.assertNotIn("mock-jev", snapshot["jev_error"])


if __name__ == "__main__":
    unittest.main()
