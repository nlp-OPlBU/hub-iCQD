"""面试进行中的周期性 JEV 检查点：逐题状态 + 五维过程分。"""
from typing import Any

from models import ArchivedEvaluationRecord, JEVInterviewState
from utils.time import now_iso

from .base.jev_client import JEVClient
from .post_interview_evaluator import normalize_questions
from .post_interview_scoring import (
    DIMENSION_LABELS,
    score_dimension_checkpoint,
    weighted_dimension_score,
)
from .post_interview_status import judge_answer_statuses

# 只有这两种状态说明候选人已经在对话中覆盖了该题；其余状态视为面试仍在进行到该题之前。
COVERED_STATUSES = {"answered", "partial"}


class LiveInterviewEvaluator:
    """用当前已收集的转写生成一次实时检查点，不修改最终报告。"""

    def __init__(self, *, client: JEVClient, api_key: str):
        self._client = client
        self._api_key = api_key

    def evaluate(self, *, state: JEVInterviewState, questions, minute: int) -> ArchivedEvaluationRecord:
        normalized = normalize_questions(questions)
        errors = []
        statuses = {}
        scores = {}
        if self._api_key:
            status_stage = judge_answer_statuses(
                client=self._client,
                state=state,
                questions=normalized,
                api_key=self._api_key,
            )
            statuses = status_stage.answer_statuses
            errors.extend(status_stage.errors)

            score_stage = score_dimension_checkpoint(
                client=self._client,
                state=state,
                api_key=self._api_key,
            )
            scores = score_stage.scores
            errors.extend(score_stage.errors)
        else:
            errors.append("未配置 DASHSCOPE_API_KEY")

        # 当前题：第一道尚未被候选人覆盖的题；全部覆盖后等于题目总数。
        covered_indexes = {
            int(key[1:])
            for key, status in statuses.items()
            if key.startswith("q") and key[1:].isdigit() and status.status in COVERED_STATUSES
        }
        current_question = next(
            (item.index for item in normalized if item.index not in covered_indexes),
            len(normalized),
        )
        answered = sum(1 for item in statuses.values() if item.status == "answered")
        covered = sum(1 for item in statuses.values() if item.status in COVERED_STATUSES)
        evaluation: dict[str, Any] = {
            "minute": minute,
            "overall_score": weighted_dimension_score(scores),
            "dimension_scores": [
                {"key": key, "label": label, "score": scores[key].score}
                for key, label in DIMENSION_LABELS.items()
                if key in scores
            ],
            "answer_statuses": {
                key: {"status": item.status, "confidence": item.confidence}
                for key, item in statuses.items()
            },
            "answered": answered,
            "covered": covered,
            "question_count": len(normalized),
            "current_question": current_question,
            "model": self._client.model,
            "error": "; ".join(errors),
        }
        return ArchivedEvaluationRecord(ts=now_iso(), evaluation=evaluation)


__all__ = ["LiveInterviewEvaluator"]
