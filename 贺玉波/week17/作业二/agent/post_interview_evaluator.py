"""Business agent for the two-stage post-interview JEV evaluation."""
from typing import Any

from models import JEVInterviewQuestion, JEVResult

from .base.jev_client import JEVClient
from .post_interview_scoring import DIMENSION_LABELS, score_interview
from .post_interview_status import judge_answer_statuses


def normalize_questions(questions: list[Any]) -> list[JEVInterviewQuestion]:
    normalized = []
    for index, source in enumerate(questions or [], 1):
        if hasattr(source, "model_dump"):
            source = source.model_dump(mode="python")
        if isinstance(source, dict):
            question = str(source.get("question") or "").strip()
            focus = str(source.get("focus") or "").strip()
            expected_points = [str(point) for point in source.get("expected_points", []) if point]
        else:
            question, focus, expected_points = str(source).strip(), "", []
        if question:
            normalized.append(JEVInterviewQuestion(
                index=index,
                question=question,
                focus=focus,
                expected_points=expected_points,
            ))
    return normalized


class PostInterviewEvaluator:
    """Classify answer coverage, score evidence, and preserve partial JEV results."""

    def __init__(self, *, client: JEVClient, api_key: str):
        self._client = client
        self._api_key = api_key

    def evaluate(self, *, state, questions) -> JEVResult:
        if not self._api_key:
            return JEVResult(available=False, error="未配置 DASHSCOPE_API_KEY")

        normalized_questions = normalize_questions(questions)
        status_stage = judge_answer_statuses(
            client=self._client,
            state=state,
            questions=normalized_questions,
            api_key=self._api_key,
        )
        score_stage = score_interview(
            client=self._client,
            state=state,
            questions=normalized_questions,
            statuses=status_stage.answer_statuses,
            api_key=self._api_key,
        )
        errors = status_stage.errors + score_stage.errors

        if score_stage.aborted:
            result = JEVResult(
                available=False,
                partial=bool(status_stage.errors),
                answer_statuses=status_stage.answer_statuses,
                error="; ".join(errors),
            )
        else:
            request_ids = status_stage.request_ids + score_stage.request_ids
            latencies = status_stage.latencies + score_stage.latencies
            expected_dimensions = set(DIMENSION_LABELS)
            available_dimensions = expected_dimensions.intersection(score_stage.scores)
            if available_dimensions and "overall" not in score_stage.scores:
                errors.append("JEV 未返回独立综合分，该项仅用于与程序加权分交叉验证")
            result = JEVResult(
                available=bool(available_dimensions),
                partial=bool(errors) or available_dimensions != expected_dimensions or "overall" not in score_stage.scores,
                model=score_stage.model or status_stage.model or self._client.model,
                request_id=request_ids[0] if request_ids else "",
                request_ids=request_ids,
                scores=score_stage.scores,
                answer_statuses=status_stage.answer_statuses,
                latency_ms=sum(latencies) if latencies else None,
                error="; ".join(errors) if errors else ("JEV 未返回可用维度评分" if not available_dimensions else ""),
            )
        return result


__all__ = ["DIMENSION_LABELS", "PostInterviewEvaluator", "normalize_questions"]
