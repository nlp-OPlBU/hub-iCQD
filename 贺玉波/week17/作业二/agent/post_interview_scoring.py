"""Stateless interview scoring criteria and JEV request helper."""
import math

from pydantic import ValidationError

from models import (
    JEVInterviewQuestion,
    JEVInterviewState,
    JEVNormalizedAnswerStatus,
    JEVNormalizedScore,
    JEVQuestionDefinition,
    JEVRawAnswer,
    JEVStageResult,
)


SCORE_LEVEL_COUNT = 5
RAW_SCORE_MAX = SCORE_LEVEL_COUNT - 1
NORMALIZED_SCORE_MAX = 100
# JEV `score` is the probability-weighted expected criterion index (0..4).
# Normalize that expected level onto the report's shared 0..100 scale.
SCORE_BANDS = ("0-19 分", "20-39 分", "40-59 分", "60-79 分", "80-100 分")


def _five_level_criteria(descriptions: list[str]) -> list[str]:
    if len(descriptions) != SCORE_LEVEL_COUNT:
        raise ValueError("每组 JEV score criteria 必须正好包含五档")
    return [f"{band}：{description}" for band, description in zip(SCORE_BANDS, descriptions)]


OVERALL_SCORE_CRITERIA = _five_level_criteria([
    "整体证据显示与岗位核心要求严重不匹配，多数回答无法证明胜任能力。",
    "只有少量相关能力证据，岗位关键要求存在明显缺口。",
    "部分岗位要求得到证明，但能力覆盖和证据强度不均衡。",
    "多数核心要求有具体、可信的回答支撑，整体具备胜任基础。",
    "核心要求均有充分且可信的证据支撑，能力深度和岗位范围高度匹配。",
])

DIMENSIONS = {
    "job_match": {
        "instruction": "只评候选人已展示的能力、经验与岗位职责、任职要求及技术栈的匹配程度；不因表达漂亮或项目细节多就自动提高匹配分。",
        "criteria": _five_level_criteria([
            "回答没有体现岗位核心要求，或主要经验与岗位方向明显不相关。",
            "只对应少数次要要求，关键职责或技能缺少相关经历支撑。",
            "能够对应部分重要要求，但核心职责覆盖不完整或匹配证据有限。",
            "多数核心职责和技能要求都能由相关经历或回答明确对应。",
            "核心要求与候选人经历高度契合，且匹配范围、复杂度和责任级别充分。",
        ]),
    },
    "professional_skill": {
        "instruction": "只评岗位所需专业知识、技术正确性、方案设计与问题解决深度；不把表达清晰或项目结果好坏重复计入本维度。",
        "criteria": _five_level_criteria([
            "核心概念或技术判断明显错误，无法提出可行的解决路径。",
            "理解停留在表面，关键方法有明显缺漏或技术选择缺乏依据。",
            "具备基础方法，但实现细节、边界条件或取舍分析不充分。",
            "方法基本正确完整，能解释实现关键点并处理常见约束。",
            "体现深入、准确的专业判断，能系统分析复杂约束、替代方案和技术权衡。",
        ]),
    },
    "evidence": {
        "instruction": "只评回答中事实、过程、个人贡献、数据结果和可核实细节的充分程度；不把技术方案是否正确或回答结构好坏重复计入本维度。",
        "criteria": _five_level_criteria([
            "几乎没有具体事实，主要是结论或无法核实的泛泛表述。",
            "只有零散例子，个人职责、行动过程和结果大多不明确。",
            "有部分具体过程或贡献，但关键数据、因果关系或验证细节缺失。",
            "能说明具体情境、本人行动和结果，重要贡献有事实支撑。",
            "证据具体且前后一致，个人贡献、量化结果、因果依据和验证方式清楚。",
        ]),
    },
    "structure": {
        "instruction": "只评回答的组织逻辑、重点顺序、论证衔接和结论完整性；不因事实多就自动认为结构好，也不重复评价口语表达。",
        "criteria": _five_level_criteria([
            "回答缺乏主线，难以判断观点、行动与结论之间的关系。",
            "信息跳跃或顺序混乱，问题核心和关键结论不突出。",
            "有基本主旨，但背景、行动、结果或推理链条存在明显断点。",
            "组织清楚，能围绕问题说明背景、行动、理由和结果。",
            "重点突出、论证连贯，能自然组织复杂信息并形成完整结论或复盘。",
        ]),
    },
    "communication": {
        "instruction": "只评口头表达是否清楚、简洁、准确、易于理解，以及是否回应了问题；不重复评技术深度、事实可信度或答案结构。",
        "criteria": _five_level_criteria([
            "表达难以理解或持续偏离问题，无法传达有效信息。",
            "表述含混、冗长或关键术语使用不清，听者难以把握要点。",
            "基本能理解，但重点不够鲜明，存在不必要重复或说明不足。",
            "表达清楚、简洁，能直接回应问题并使用恰当细节说明。",
            "表达准确自然，能按听者需要调整详略，复杂观点也易于理解。",
        ]),
    },
}
DIMENSION_LABELS = {
    "job_match": "岗位匹配度",
    "professional_skill": "专业能力",
    "evidence": "项目事实证据",
    "structure": "回答结构",
    "communication": "表达清晰度",
}


def _score_item(instructions: str, criteria: list[str]) -> JEVQuestionDefinition:
    return JEVQuestionDefinition(type="score", instructions=instructions, criteria=criteria)


def _question_score_criteria(item: JEVInterviewQuestion) -> list[str]:
    focus = item.focus or "该问题的核心能力"
    points = "、".join(item.expected_points) or "问题直接要求的关键内容"
    return _five_level_criteria([
        f"回答偏题或关键事实错误，几乎没有触及“{focus}”。",
        f"只泛泛谈到“{focus}”，没有解释相关方法，也未覆盖关键点：{points}。",
        f"能解释“{focus}”的部分内容，覆盖了部分要点，但过程、理由或结果仍不完整：{points}。",
        f"对“{focus}”的回答基本正确、具体，覆盖了大多数要点，并说明关键做法或理由：{points}。",
        f"对“{focus}”的回答准确完整，覆盖关键要点，并结合具体实现、技术取舍或结果形成充分论证：{points}。",
    ])


def _normalize_scores(raw_answers) -> dict[str, JEVNormalizedScore]:
    scores = {}
    for key, item in (raw_answers or {}).items():
        try:
            answer = JEVRawAnswer.model_validate(item)
        except (ValidationError, TypeError):
            continue
        if answer.type != "score" or answer.score is None:
            continue
        expected_level = float(answer.score)
        if not math.isfinite(expected_level):
            continue
        expected_level = max(0.0, min(float(RAW_SCORE_MAX), expected_level))
        confidence = float(answer.confidence or 0)
        scores[key] = JEVNormalizedScore(
            score=round(expected_level * NORMALIZED_SCORE_MAX / RAW_SCORE_MAX, 1),
            confidence=round(max(0.0, min(1.0, confidence)), 4),
            probabilities=answer.probabilities or {},
        )
    return scores


def _base_score_questions() -> dict[str, JEVQuestionDefinition]:
    """Overall plus five-dimension score definitions shared by checkpoints and the final report."""
    base_questions = {
        "overall": _score_item(
            "结合完整历史对话，对候选人的整体岗位胜任度给出独立综合判断，仅用于与程序加权分交叉验证；不得代替分维度评分。依据岗位要求和明确证据，不猜测缺失事实。",
            OVERALL_SCORE_CRITERIA,
        )
    }
    for key, dimension in DIMENSIONS.items():
        base_questions[key] = _score_item(
            dimension["instruction"] + "只依据转写中可观察到的岗位相关表现，不考虑个人敏感属性。",
            dimension["criteria"],
        )
    return base_questions


def weighted_dimension_score(scores: dict[str, JEVNormalizedScore]) -> float | None:
    """Equal-weight average of the five available dimension scores."""
    values = [float(scores[key].score) for key in DIMENSION_LABELS if key in scores]
    return round(sum(values) / len(values), 1) if values else None


def score_dimension_checkpoint(*, client, state, api_key: str) -> JEVStageResult:
    """Score only overall plus five dimensions for one realtime checkpoint."""
    result = JEVStageResult()
    base_questions = _base_score_questions()
    payload, error = client.request(state=state, questions=base_questions, api_key=api_key)
    if error:
        result.errors.append(error)
        result.aborted = True
        return result
    result.scores = _normalize_scores(payload.answers)
    if payload.request_id:
        result.request_ids.append(payload.request_id)
    if payload.latency_ms is not None:
        result.latencies.append(payload.latency_ms)
    result.model = payload.model or result.model
    missing = sorted(set(base_questions) - set(result.scores))
    if missing:
        result.errors.append("缺少评分项：" + ", ".join(missing))
    return result


def score_interview(
    *,
    client,
    state,
    questions: list[JEVInterviewQuestion],
    statuses: dict[str, JEVNormalizedAnswerStatus],
    api_key: str,
) -> JEVStageResult:
    """Score overall performance, dimensions, and each planned question."""
    base_questions = _base_score_questions()

    question_items = []
    status_labels = {
        "answered": "已回答",
        "partial": "部分回答",
        "unanswered": "已提问但未回答",
        "not_asked": "未提问",
        "insufficient_evidence": "回答缺乏足够证据",
    }
    for item in questions:
        status = statuses.get(f"q{item.index}")
        if status and status.status in {"not_asked", "unanswered"}:
            # 未提问不归责候选人；未回答保留状态，但不虚构一个最低回答质量分。
            continue
        status_label = status_labels.get(status.status if status else "", "状态暂不可用")
        instructions = (
            f"评估候选人对此题的回答质量：{item.question}。考察重点：{item.focus or '岗位相关能力'}。"
            f"第一阶段判断该题为“{status_label}”。仅按回答本身和本题专属 criteria 评分；部分回答按已覆盖内容评估，"
            "证据不足不等于完全没有能力，不要仅凭状态标签直接套用最低档，也不要把未提问或未回答强行计为回答质量分。"
        )
        question_items.append((item.index, _score_item(instructions, _question_score_criteria(item))))

    batches = [dict(base_questions)]
    for index, item in question_items[:10]:
        batches[0][f"q{index}"] = item
    for offset in range(10, len(question_items), 10):
        batches.append({f"q{index}": item for index, item in question_items[offset:offset + 10]})

    if isinstance(state, JEVInterviewState):
        score_state = state.model_dump(mode="json", exclude_unset=True)
    elif isinstance(state, dict):
        score_state = dict(state)
    else:
        score_state = {"transcript": state}
    score_state["question_answer_statuses"] = {key: item.status for key, item in statuses.items()}

    result = JEVStageResult()
    for batch_number, typed_questions in enumerate(batches):
        payload, error = client.request(state=score_state, questions=typed_questions, api_key=api_key)
        if error:
            result.errors.append(error)
            if batch_number == 0:
                result.aborted = True
                return result
            break
        result.scores.update(_normalize_scores(payload.answers))
        if payload.request_id:
            result.request_ids.append(payload.request_id)
        if payload.latency_ms is not None:
            result.latencies.append(payload.latency_ms)
        result.model = payload.model or result.model

    expected = set(base_questions) | {f"q{index}" for index, _ in question_items}
    missing = sorted(expected - set(result.scores))
    if missing:
        result.errors.append("缺少评分项：" + ", ".join(missing))
    return result


__all__ = [
    "DIMENSION_LABELS",
    "score_dimension_checkpoint",
    "score_interview",
    "weighted_dimension_score",
]
