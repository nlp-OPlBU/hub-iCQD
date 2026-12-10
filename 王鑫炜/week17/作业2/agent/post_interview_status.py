"""Stateless question answer-status policy and JEV request helper."""
from pydantic import ValidationError

from models import (
    JEVInterviewQuestion,
    JEVNormalizedAnswerStatus,
    JEVQuestionDefinition,
    JEVRawAnswer,
    JEVStageResult,
)


ANSWER_STATUS_CRITERIA = {
    "answered": "面试官问过该题，或候选人主动完整谈到该题；回答覆盖核心要求并包含足以判断的相关事实。",
    "partial": "候选人有实质回答，但只覆盖了部分核心要求，仍缺少一个或多个关键方面。",
    "unanswered": "面试官明确问过该题，但候选人没有给出相关回答、明确拒答，或回答完全偏题。",
    "not_asked": "面试官没有问到该题，且候选人也没有在其他对话中主动回答；这是面试流程遗漏，不归责候选人。",
    "insufficient_evidence": "候选人尝试回答该题，但只有笼统结论或无法核实的说法，缺少判断能力所需的实现细节、个人贡献或结果证据。",
}


def _answer_status_item(item: JEVInterviewQuestion) -> JEVQuestionDefinition:
    points = "；".join(item.expected_points) if item.expected_points else "无额外参考要点"
    return JEVQuestionDefinition(
        type="choice",
        instructions=(
            "只根据 state 中的完整历史对话，分别判断面试官是否问过该题、候选人是否作答，以及回答证据是否足够。"
            f"问题：{item.question}。考察重点：{item.focus or '岗位相关能力'}。"
            f"参考覆盖点：{points}。如果回答分散在多轮对话中，请合并判断。"
            "按 criteria 选择最符合的一项。若面试官没有问且候选人没有主动回答，选 not_asked；不能把它标为 unanswered。"
        ),
        criteria=ANSWER_STATUS_CRITERIA,
    )


def _normalize_answer_statuses(raw_answers) -> dict[str, JEVNormalizedAnswerStatus]:
    statuses = {}
    for key, item in (raw_answers or {}).items():
        try:
            answer = JEVRawAnswer.model_validate(item)
        except (ValidationError, TypeError):
            continue
        if answer.type != "choice" or answer.choice not in ANSWER_STATUS_CRITERIA:
            continue
        confidence = float(answer.confidence or 0)
        statuses[key] = JEVNormalizedAnswerStatus(
            status=answer.choice,
            confidence=round(max(0.0, min(1.0, confidence)), 4),
            probabilities=answer.probabilities or {},
        )
    return statuses


def judge_answer_statuses(
    *,
    client,
    state,
    questions: list[JEVInterviewQuestion],
    api_key: str,
) -> JEVStageResult:
    """Classify question coverage in batches without keeping per-call state."""
    result = JEVStageResult()
    for offset in range(0, len(questions), 16):
        batch_items = questions[offset:offset + 16]
        batch = {f"q{item.index}": _answer_status_item(item) for item in batch_items}
        payload, error = client.request(state=state, questions=batch, api_key=api_key)
        if error:
            result.errors.append("回答状态判断失败：" + error)
            continue
        result.answer_statuses.update(_normalize_answer_statuses(payload.answers))
        if payload.request_id:
            result.request_ids.append(payload.request_id)
        if payload.latency_ms is not None:
            result.latencies.append(payload.latency_ms)
        result.model = payload.model or result.model

    expected = {f"q{item.index}" for item in questions}
    missing = sorted(expected - set(result.answer_statuses))
    if missing:
        result.errors.append("缺少回答状态：" + ", ".join(missing))
    return result


__all__ = ["ANSWER_STATUS_CRITERIA", "judge_answer_statuses"]
