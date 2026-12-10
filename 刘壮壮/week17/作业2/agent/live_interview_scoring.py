"""面试进行中的轻量 JEV 实时阶段打分（单次请求覆盖 overall + 五维度）。"""
from typing import Any, Optional

from models import (
    InterviewDimensionScore,
    InterviewTranscriptEntry,
    JEVInterviewState,
    LiveScoreSnapshot,
)
from utils.time import now_iso

from .base.jev_client import JEVClient
from .post_interview_scoring import (
    DIMENSIONS,
    DIMENSION_LABELS,
    OVERALL_SCORE_CRITERIA,
    _normalize_scores,
    _score_item,
)


def _format_elapsed(seconds: int) -> str:
    seconds = max(0, int(seconds))
    minutes, rem = divmod(seconds, 60)
    return f"{minutes} 分 {rem} 秒" if minutes else f"{rem} 秒"


def score_live_snapshot(
    *,
    client: JEVClient,
    api_key: str,
    round_index: int,
    elapsed_seconds: int,
    job_description: str,
    candidate_resume: str,
    evaluation_criteria: str,
    transcript: list[Any],
    previous_overall_score: Optional[float] = None,
) -> LiveScoreSnapshot:
    """对当前累计对话转写执行一次轻量 JEV 实时打分，返回 LiveScoreSnapshot。"""
    entries = [InterviewTranscriptEntry.model_validate(item) for item in (transcript or [])]
    turn_count = len(entries)
    user_turn_count = sum(1 for item in entries if item.role == "user")
    ts = now_iso()

    if not api_key:
        return LiveScoreSnapshot(
            round_index=round_index,
            ts=ts,
            elapsed_seconds=elapsed_seconds,
            turn_count=turn_count,
            user_turn_count=user_turn_count,
            available=False,
            error="未配置 DASHSCOPE_API_KEY，跳过实时打分",
        )

    stage_hint = (
        f"当前为模拟面试进行中的第 {round_index} 次定时阶段评估（已进行 {_format_elapsed(elapsed_seconds)}，"
        f"累计 {turn_count} 条对话）。对话尚未结束，请仅基于目前已产生的真实问答表现进行阶段性评估，"
        "不要因为后续面试题尚未提问而给予低分惩罚，也不要臆测尚未发生的回答，不考虑个人敏感属性。"
    )

    typed_questions = {
        "overall": _score_item(
            stage_hint + "结合当前已完成的对话，对候选人目前展现出的整体岗位胜任度给出独立阶段综合判断。",
            OVERALL_SCORE_CRITERIA,
        )
    }
    for key, dimension in DIMENSIONS.items():
        typed_questions[key] = _score_item(
            stage_hint + dimension["instruction"],
            dimension["criteria"],
        )

    state = JEVInterviewState(
        job_description=job_description or "",
        candidate_resume=candidate_resume or "",
        evaluation_criteria=evaluation_criteria or "",
        transcript=entries,
    )

    payload, error = client.request(state=state, questions=typed_questions, api_key=api_key)
    if error or payload is None:
        return LiveScoreSnapshot(
            round_index=round_index,
            ts=ts,
            elapsed_seconds=elapsed_seconds,
            turn_count=turn_count,
            user_turn_count=user_turn_count,
            available=False,
            error=error or "JEV 实时打分未返回有效结果",
        )

    scores = _normalize_scores(payload.answers)
    dimension_scores = [
        InterviewDimensionScore(dimension=label, score=scores[key].score)
        for key, label in DIMENSION_LABELS.items()
        if key in scores
    ]
    available_dim_values = [float(scores[key].score) for key in DIMENSION_LABELS if key in scores]
    overall_score = (
        round(sum(available_dim_values) / len(available_dim_values), 1)
        if available_dim_values else None
    )
    model_overall = scores.get("overall")
    model_overall_score = model_overall.score if model_overall else None

    if overall_score is None and model_overall_score is not None:
        overall_score = float(model_overall_score)

    delta = None
    if overall_score is not None and previous_overall_score is not None:
        delta = round(float(overall_score) - float(previous_overall_score), 1)

    confidence_values = [item.confidence for item in scores.values() if item.confidence]
    avg_confidence = (
        round(sum(confidence_values) / len(confidence_values), 4)
        if confidence_values else None
    )

    return LiveScoreSnapshot(
        round_index=round_index,
        ts=ts,
        elapsed_seconds=elapsed_seconds,
        turn_count=turn_count,
        user_turn_count=user_turn_count,
        available=overall_score is not None,
        overall_score=overall_score,
        model_overall_score=model_overall_score,
        delta=delta,
        dimension_scores=dimension_scores,
        confidence=avg_confidence,
        latency_ms=payload.latency_ms,
        model=payload.model or client.model,
        error="" if overall_score is not None else "JEV 实时打分未返回可用维度分数",
    )


__all__ = ["score_live_snapshot"]
