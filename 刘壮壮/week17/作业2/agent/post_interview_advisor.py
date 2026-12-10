"""面试结束后为候选人生成结构化复盘与改进建议的 Agent。"""
import time
from typing import Any, Optional

from models import (
    CandidateAdvice,
    CandidateAdvicePayload,
    InterviewEvaluationReport,
    InterviewTranscriptEntry,
    LiveScoreSnapshot,
)

from .base.llm_client import LLMClient


ADVISOR_INSTRUCTIONS = """你是一位资深技术/业务面试官兼职业辅导教练。请根据一场刚结束的模拟面试档案，为候选人撰写客观、具体、可执行的复盘与提升建议。

必须严格遵守以下原则：
1. 事实锚定：所有亮点、短板与逐题建议必须基于真实对话转写，不得编造候选人未提及的项目经历或回答内容。
2. 分数对齐：以 JEV 给出的各维度得分和逐题状态作为客观锚点，优先诊断低分维度以及状态为 partial、insufficient_evidence、unanswered 的题目，不得与分数明显矛盾。
3. 要点对照：结合每道题的考察重点（focus）和参考要点（expected_points），明确指出候选人遗漏了哪些关键点，并给出简明、可直接套用的改进回答思路（如 STAR 结构、量化结果、技术权衡等）。
4. 过程节奏：若提供了面试期间的分钟级实时打分轨迹，请分析候选人在面试过程中的状态变化（如热身慢热、高开低走、中后段发力等）并给出临场节奏建议；若无实时打分记录则简明说明“本次未记录过程实时分”。
5. 合规边界：只评估与岗位胜任相关的专业表现，绝不推断或评论年龄、性别、外貌、婚育等个人敏感属性；明确以“模拟练习复盘”口吻鼓励改进，不得给出录用或淘汰决定。
6. 语言风格：中文输出，条理清晰、真诚务实、拒绝空洞套话。"""

STATUS_LABELS = {
    "answered": "已回答",
    "partial": "部分回答",
    "unanswered": "已提问未回答",
    "not_asked": "未提问",
    "insufficient_evidence": "证据不足",
    "unknown": "状态待确认",
}


def _trim(text: str, max_chars: int) -> str:
    value = str(text or "").strip()
    if len(value) <= max_chars:
        return value
    return value[:max_chars].rstrip() + "\n…（已截断）"


def _format_questions_and_results(questions: list[Any], report: InterviewEvaluationReport) -> str:
    if not questions:
        return "（无预设题目）"
    lines = []
    results = report.question_results or []
    for idx, raw_q in enumerate(questions, 1):
        if hasattr(raw_q, "model_dump"):
            raw_q = raw_q.model_dump(mode="python")
        if isinstance(raw_q, dict):
            question = str(raw_q.get("question") or "").strip()
            category = str(raw_q.get("category") or "")
            focus = str(raw_q.get("focus") or "").strip()
            points = [str(p).strip() for p in raw_q.get("expected_points", []) if str(p).strip()]
        else:
            question, category, focus, points = str(raw_q or "").strip(), "", "", []

        res = results[idx - 1] if idx <= len(results) else None
        status = STATUS_LABELS.get(res.status if res else "unknown", "状态待确认")
        score_text = f"{res.score} 分" if (res and res.score is not None) else "无分数"
        lines.append(f"Q{idx}（{category or '面试题'} | 状态：{status} | 得分：{score_text}）：{question}")
        if focus:
            lines.append(f"  - 考察重点：{focus}")
        if points:
            lines.append(f"  - 参考要点：{'；'.join(points)}")
    return "\n".join(lines)


def _format_live_scores(live_scores: list[LiveScoreSnapshot]) -> str:
    valid = [item for item in (live_scores or []) if item.available and not item.skipped and item.overall_score is not None]
    if not valid:
        return "（本次面试未产生有效的过程分钟级实时打分记录）"
    lines = []
    for item in valid:
        mins, secs = divmod(max(0, int(item.elapsed_seconds or 0)), 60)
        delta_text = ""
        if item.delta is not None:
            sign = "+" if float(item.delta) > 0 else ""
            delta_text = f"（较上次 {sign}{item.delta}）"
        dims = "、".join(
            f"{d.dimension}:{d.score}" for d in (item.dimension_scores or []) if d.score is not None
        )
        lines.append(
            f"- 第 {item.round_index} 次（{mins:02d}:{secs:02d}，累计 {item.turn_count} 条对话）："
            f"综合分 {item.overall_score}{delta_text}" + (f" | {dims}" if dims else "")
        )
    return "\n".join(lines)


def _format_transcript(transcript: list[InterviewTranscriptEntry]) -> str:
    if not transcript:
        return "（无对话转写）"
    lines = []
    for idx, entry in enumerate(transcript, 1):
        speaker = "候选人" if entry.role == "user" else "面试官"
        lines.append(f"[{idx}] {speaker}：{entry.text}")
    return _trim("\n".join(lines), 12000)


class PostInterviewAdvisorAgent:
    """基于 OpenAI Agents SDK，在面试结束后生成面向候选人的结构化改进建议。"""

    def __init__(self, *, client: Optional[LLMClient] = None, model: str = "", api_key: str = "", base_url: str = ""):
        self._client = client or LLMClient(model=model, api_key=api_key, base_url=base_url)

    def generate_advice(
        self,
        *,
        title: str,
        role_summary: str,
        job_description: str,
        candidate_resume: str,
        evaluation_criteria: str,
        questions: list[Any],
        transcript: list[InterviewTranscriptEntry],
        report: InterviewEvaluationReport,
        live_scores: list[LiveScoreSnapshot],
    ) -> CandidateAdvice:
        if not self._client.api_key:
            return CandidateAdvice(
                available=False,
                model=self._client.model,
                error="未配置 OPENAI_API_KEY，暂无法生成面试后改进建议",
            )

        dim_lines = [
            f"- {d.dimension}：{d.score if d.score is not None else '—'} / 100"
            for d in (report.dimension_scores or [])
        ]
        prompt_parts = [
            f"## 面试岗位\n岗位名称：{title or '模拟面试'}",
            f"岗位摘要：{role_summary.strip()}" if role_summary.strip() else "",
            f"岗位说明：\n{_trim(job_description, 2500)}" if job_description.strip() else "",
            f"评价标准：{evaluation_criteria}" if evaluation_criteria.strip() else "",
            f"## 候选人简历\n{_trim(candidate_resume, 3000)}" if candidate_resume.strip() else "",
            "## JEV 最终量化评估结果\n"
            f"- 五维加权总分：{report.overall_score if report.overall_score is not None else '暂不可用'} / 100\n"
            + ("\n".join(dim_lines) if dim_lines else "- 暂无分维度得分"),
            f"## 面试过程分钟级实时打分轨迹\n{_format_live_scores(live_scores)}",
            f"## 面试题目、参考要点与 JEV 逐题判定\n{_format_questions_and_results(questions, report)}",
            f"## 完整面试对话转写\n{_format_transcript(transcript)}",
            "请严格按照输出 Schema 为候选人生成专业、具体、有证据支撑的面试复盘与改进建议。"
            "对于未提问（not_asked）的题目，可在 question_advice 中简短提示若后续被问到应如何准备，或重点覆盖已作答/部分回答/证据不足的题目。",
        ]
        prompt = "\n\n".join(part for part in prompt_parts if part)

        t0 = time.perf_counter()
        try:
            output = self._client.run_structured(
                name="PostInterviewAdvisorAgent",
                instructions=ADVISOR_INSTRUCTIONS,
                output_type=CandidateAdvicePayload,
                prompt=prompt,
            )
            elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
            payload = CandidateAdvicePayload.model_validate(output)
            return CandidateAdvice(
                available=True,
                model=self._client.model,
                latency_ms=elapsed_ms,
                **payload.model_dump(mode="python"),
            )
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
            return CandidateAdvice(
                available=False,
                model=self._client.model,
                latency_ms=elapsed_ms,
                error=f"建议 Agent 生成失败：{exc}",
            )


__all__ = ["PostInterviewAdvisorAgent"]
