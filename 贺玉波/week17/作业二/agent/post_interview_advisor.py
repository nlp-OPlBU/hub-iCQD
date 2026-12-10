"""面试结束后的辅导 Agent：把转写与 JEV 评分转成可执行的改进建议。"""
from models import InterviewAdvice, InterviewEvaluationReport, InterviewQuestion, InterviewTranscriptEntry

from .base.llm_client import LLMClient

STATUS_LABELS = {
    "answered": "已回答",
    "partial": "部分回答",
    "unanswered": "已提问未回答",
    "not_asked": "未提问",
    "insufficient_evidence": "证据不足",
    "unknown": "待确认",
}

INSTRUCTIONS = """你是一名资深面试教练，负责把一场已经结束的模拟面试变成候选人可以立即执行的改进建议。
只依据提供的岗位信息、简历、完整转写和 JEV 结构化评分，不得编造经历、项目、数据或岗位要求。
不评价年龄、性别、民族、婚育、健康等敏感个人属性，也不给出录用或不录用结论。
输出要求：
- summary：2-3 句总体评价，点明本次面试最突出的优势和最主要的问题。
- strengths：3-5 条，每条对应转写中的具体表现，说明候选人做了什么、为什么有效。
- improvements：3-5 条，每条指出具体不足，并给出下一次面试可以直接采用的改进做法。
用中文，面向候选人本人，语气直接、务实；不要复述分数表，不要空泛地说“多加练习”。"""


def _score_text(value) -> str:
    if value is None:
        return "—"
    try:
        return f"{float(value):g}"
    except (TypeError, ValueError):
        return str(value)


def _question_lines(questions, report: InterviewEvaluationReport) -> list[str]:
    results = report.question_results or []
    lines = []
    for index, item in enumerate(questions or [], 1):
        if isinstance(item, InterviewQuestion):
            question, category = item.question, item.category
        elif isinstance(item, dict):
            question, category = str(item.get("question") or ""), str(item.get("category") or "")
        else:
            question, category = str(item or ""), ""
        if not question:
            continue
        category_label = "技术题" if category == "technical" else ("非技术题" if category == "non_technical" else "面试题")
        result = results[index - 1] if index <= len(results) else None
        status = STATUS_LABELS.get(result.status if result else "", "待确认")
        lines.append(f"Q{index}（{category_label}）{question}｜状态：{status}｜得分：{_score_text(result.score if result else None)}")
    return lines


def _prompt(*, job_description: str, resume: str, transcript: list[InterviewTranscriptEntry], questions, report) -> str:
    dimension_text = "；".join(
        f"{item.dimension} {_score_text(item.score)}" for item in (report.dimension_scores or [])
    ) or "（无可用维度分）"
    transcript_lines = [
        f"{'候选人' if entry.role == 'user' else '面试官'}：{entry.text}"
        for entry in transcript
    ]
    parts = [
        "【岗位信息】",
        job_description.strip() or "（未提供）",
        "",
        "【候选人简历】",
        resume.strip() or "（未提供）",
        "",
        "【JEV 评分】",
        f"五维加权分：{_score_text(report.overall_score)}；各维度：{dimension_text}",
        "逐题状态与得分：",
        *(_question_lines(questions, report) or ["（无题目记录）"]),
        "",
        "【完整转写】",
        "\n".join(transcript_lines) or "（无转写）",
        "",
        "请基于以上材料输出总体评价、表现亮点和提升建议。",
    ]
    return "\n".join(parts)


class PostInterviewAdvisor:
    """Generate summary/strengths/improvements from one finished interview."""

    def __init__(self, *, llm_client: LLMClient):
        self._llm_client = llm_client

    def advise(
        self,
        *,
        job_description: str,
        resume: str,
        transcript: list[InterviewTranscriptEntry],
        questions,
        report: InterviewEvaluationReport,
    ) -> InterviewAdvice:
        advice = self._llm_client.run_structured(
            name="Post Interview Advisor",
            instructions=INSTRUCTIONS,
            output_type=InterviewAdvice,
            prompt=_prompt(
                job_description=job_description,
                resume=resume,
                transcript=transcript,
                questions=questions,
                report=report,
            ),
        )
        if not isinstance(advice, InterviewAdvice):
            advice = InterviewAdvice.model_validate(advice)
        return advice


__all__ = ["PostInterviewAdvisor"]
