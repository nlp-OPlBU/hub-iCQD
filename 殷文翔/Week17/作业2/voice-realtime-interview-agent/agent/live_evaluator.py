"""Run interim JEV evaluations without blocking realtime voice processing."""
import logging
import threading
import time
from typing import Literal, TYPE_CHECKING

from config import (
    JEV_MODEL,
    JEV_URL,
    LIVE_EVAL_FALLBACK_SECONDS,
    LIVE_EVAL_MIN_INTERVAL_SECONDS,
    LIVE_EVAL_MIN_NEW_CHARS,
    jev_api_key,
)
from models import ArchivedEvaluationRecord, JEVInterviewState, JEVResult, LiveEvaluationSnapshot
from service.report import assemble_interview_report
from utils.time import now_iso

from .base.jev_client import JEVClient
from .post_interview_evaluator import PostInterviewEvaluator

if TYPE_CHECKING:
    from .realtime_interviewer import RealtimeInterviewerAgent


logger = logging.getLogger(__name__)
COVERED_STATUSES = {"answered", "partial", "insufficient_evidence"}
Trigger = Literal["turn", "interval"]


class _EvaluationStopped(Exception):
    pass


class _LiveJEVClient(JEVClient):
    """Skip subsequent JEV batches when the live session has ended."""

    def __init__(self, stopped):
        super().__init__(url=JEV_URL, model=JEV_MODEL)
        self._stopped = stopped

    def request(self, *, state, questions, api_key):
        if self._stopped():
            raise _EvaluationStopped
        return super().request(state=state, questions=questions, api_key=api_key)


class LiveInterviewEvaluator:
    """Schedule one JEV evaluation at a time and coalesce speech during the call."""

    def __init__(self, session: "RealtimeInterviewerAgent"):
        self._session = session
        self._condition = threading.Condition()
        self._stopped = threading.Event()
        self._user_chars = 0
        self._evaluated_user_chars = 0
        self._sequence = 0
        self._last_eval_at = time.monotonic()
        self._busy = False
        self._pending: Trigger | None = None
        self._thread = threading.Thread(target=self._run, name=f"live-eval-{session.id[:8]}", daemon=True)

    def start(self):
        self._thread.start()

    def stop(self):
        with self._condition:
            self._stopped.set()
            self._condition.notify()

    def on_candidate_text(self, text: str):
        with self._condition:
            self._user_chars += len(text)

    def on_turn(self):
        self._schedule("turn")

    def check_interval(self):
        self._schedule("interval")

    def _is_stopped(self):
        return self._stopped.is_set() or self._session.closed.is_set()

    def _schedule(self, trigger: Trigger):
        with self._condition:
            if self._is_stopped() or self._busy:
                return
            if self._user_chars - self._evaluated_user_chars < LIVE_EVAL_MIN_NEW_CHARS:
                return
            interval = LIVE_EVAL_FALLBACK_SECONDS if trigger == "interval" else LIVE_EVAL_MIN_INTERVAL_SECONDS
            first_turn = trigger == "turn" and self._sequence == 0
            if not first_turn and time.monotonic() - self._last_eval_at < interval:
                return
            self._busy = True
            self._pending = trigger
            self._condition.notify()

    def _run(self):
        config = self._session.config
        api_key = jev_api_key()
        evaluator = PostInterviewEvaluator(client=_LiveJEVClient(self._is_stopped), api_key=api_key)
        while True:
            with self._condition:
                self._condition.wait_for(lambda: self._is_stopped() or self._pending is not None, timeout=1)
                if self._is_stopped():
                    return
                trigger = self._pending
                if trigger is None:
                    continue
                self._pending = None
                sequence = self._sequence + 1

            transcript = self._session.transcript_snapshot()
            user_texts = [entry["text"] for entry in transcript if entry["role"] == "user"]
            evaluated_chars = sum(map(len, user_texts))
            if self._is_stopped():
                return
            try:
                result = evaluator.evaluate(
                    state=JEVInterviewState(
                        job_description=config.topic,
                        candidate_resume=config.resume,
                        evaluation_criteria=config.evaluation_criteria,
                        transcript=transcript,
                    ),
                    questions=config.questions,
                )
            except _EvaluationStopped:
                return
            except Exception:
                result = JEVResult(available=False, error="JEV 实时评估失败")
            completed_at = time.monotonic()
            if self._is_stopped():
                return

            report = assemble_interview_report(config.questions, result)
            error = result.error.replace(api_key, "[已隐藏]") if api_key else result.error
            snapshot = LiveEvaluationSnapshot(
                ts=now_iso(),
                sequence=sequence,
                trigger=trigger,
                turn_count=len(transcript),
                covered_count=sum(item.status in COVERED_STATUSES for item in report.question_results),
                total_questions=len(config.questions),
                overall_score=report.overall_score,
                dimension_scores=report.dimension_scores,
                question_results=report.question_results,
                jev_available=result.available,
                jev_partial=result.partial,
                jev_error=error,
                latency_ms=result.latency_ms,
            )
            payload = snapshot.model_dump(mode="json", exclude_unset=True)
            if self._is_stopped():
                return
            try:
                self._session.archive.append_jsonl(
                    "live_evaluations.jsonl",
                    ArchivedEvaluationRecord(
                        ts=snapshot.ts, answer=user_texts[-1] if user_texts else "", evaluation=payload,
                    ),
                )
            except OSError:
                logger.warning("Could not archive live evaluation for session %s", self._session.id)

            with self._condition:
                if self._is_stopped():
                    return
                self._session.emit("local.live_evaluation", {"evaluation": payload})
                self._sequence = sequence
                self._last_eval_at = completed_at
                self._evaluated_user_chars = evaluated_chars
                # Anything beyond the captured snapshot is one speech-driven follow-up.
                self._busy = self._user_chars > evaluated_chars
                self._pending = "turn" if self._busy else None
