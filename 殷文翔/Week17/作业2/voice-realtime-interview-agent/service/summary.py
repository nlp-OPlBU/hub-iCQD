"""Render a readable Markdown recap from one archived interview."""
from typing import Any

from models import (
    ArchivedSessionConfig,
    InterviewArchiveMetadata,
    InterviewEvaluationReport,
    InterviewTranscriptEntry,
)


STATUS_LABELS = {
    "answered": "已回答",
    "partial": "部分回答",
    "unanswered": "已提问未回答",
    "not_asked": "未提问",
    "insufficient_evidence": "证据不足",
    "unknown": "待确认",
}
CATEGORY_LABELS = {"technical": "技术题", "non_technical": "非技术题"}


def _score(value: Any) -> str:
    if value is None:
        return "—"
    try:
        return f"{float(value):g}"
    except (TypeError, ValueError):
        return str(value)


def _table_cell(value: Any) -> str:
    return str(value if value is not None else "—").replace("|", "\\|").replace("\r", "").replace("\n", "<br>")


def _quote(value: str) -> str:
    lines = str(value or "").strip().splitlines()
    if not lines:
        return "> （无内容）"
    return "\n".join("> " + line if line else ">" for line in lines)


def _question_values(item: Any):
    if hasattr(item, "model_dump"):
        item = item.model_dump(mode="python")
    if isinstance(item, dict):
        return (
            str(item.get("question") or "").strip(),
            str(item.get("category") or ""),
            str(item.get("focus") or "").strip(),
            [str(point).strip() for point in item.get("expected_points", []) if str(point).strip()],
        )
    return str(item or "").strip(), "", "", []


def _duration(seconds: Any) -> str:
    if seconds is None:
        return "—"
    try:
        seconds = max(0, int(float(seconds)))
    except (TypeError, ValueError):
        return str(seconds)
    minutes, remainder = divmod(seconds, 60)
    return f"{minutes} 分 {remainder} 秒" if minutes else f"{remainder} 秒"


def _timestamp(value: Any) -> str:
    return str(value or "时间未知").replace("T", " ").replace("Z", " UTC")


def render_interview_summary(
    *,
    metadata: InterviewArchiveMetadata,
    config: ArchivedSessionConfig,
    job_description: str,
    role_summary: str,
    transcript: list[InterviewTranscriptEntry],
    report: InterviewEvaluationReport,
) -> str:
    """Build the downloadable per-session Markdown summary."""
    jev = report.jev
    if jev is None:
        jev_status = "未返回 JEV 结果"
    elif not jev.available:
        jev_status = "不可用"
    elif jev.partial:
        jev_status = "部分结果"
    else:
        jev_status = "完整结果"

    lines = [
        f"# {metadata.title or config.title or '模拟面试'} · 面试总结",
        "",
        f"> 面试时间：{_timestamp(metadata.started_at or metadata.created_at)}  ",
        f"> 面试时长：{_duration(metadata.duration_seconds)}  ",
        f"> 评价状态：{jev_status}" + (f" · JEV 模型：{jev.model}" if jev and jev.model else ""),
        "",
        "---",
        "",
        "## 评价摘要",
        "",
        f"**五维加权分：{_score(report.overall_score)} / 100**（五个能力维度等权；缺少维度时按可用维度重归一）",
        "",
    ]
    model_overall_score = report.model_overall_score
    if model_overall_score is None and jev and jev.scores.get("overall"):
        model_overall_score = jev.scores["overall"].score
    if model_overall_score is not None:
        difference = (
            f"；与五维加权分相差 {abs(float(report.overall_score) - float(model_overall_score)):.1f} 分"
            if report.overall_score is not None else ""
        )
        lines.extend([f"JEV 独立综合评分：{_score(model_overall_score)} / 100（交叉验证{difference}）。", ""])
    if jev and jev.error:
        lines.extend([f"> JEV 提示：{jev.error}", ""])

    has_advice_prose = bool(
        report.summary
        or report.strengths
        or report.improvements
        or report.next_steps
        or report.recommendation
    )
    if has_advice_prose or report.advice_status in ("failed", "unavailable"):
        lines.extend(["## AI 面试教练建议", ""])
        if report.advice_model:
            lines.extend([f"> 建议模型：{report.advice_model}", ""])
        if report.advice_error and not has_advice_prose:
            lines.extend([f"> 建议提示：{report.advice_error}", ""])
        if report.summary:
            lines.extend([report.summary, ""])
        if report.strengths:
            lines.extend(["### 表现亮点", ""])
            lines.extend(f"- {item}" for item in report.strengths)
            lines.append("")
        if report.improvements:
            lines.extend(["### 优先提升项", ""])
            lines.extend(f"- {item}" for item in report.improvements)
            lines.append("")
        if report.next_steps:
            lines.extend(["### 下一步练习清单", ""])
            lines.extend(f"- {item}" for item in report.next_steps)
            lines.append("")
        if report.recommendation:
            lines.extend(["### 复盘提示", "", report.recommendation, ""])

    lines.extend(["## 岗位说明", ""])
    if role_summary.strip():
        lines.extend(["**岗位摘要**", "", _quote(role_summary), ""])
    lines.extend(["**原始岗位信息**", "", _quote(job_description), ""])

    lines.extend(["## 面试问题与回答要点", ""])
    if not config.questions:
        lines.extend(["未找到归档的面试问题。", ""])
    else:
        results = report.question_results
        for index, item in enumerate(config.questions, 1):
            question, category, focus, expected_points = _question_values(item)
            result = results[index - 1] if index <= len(results) else None
            category_label = CATEGORY_LABELS.get(category, "面试题")
            lines.extend([f"### Q{index} · {category_label}", "", _quote(question), ""])
            if focus:
                lines.extend([f"**考察重点：** {focus}", ""])
            if expected_points:
                lines.extend(["**回答参考要点：**", ""])
                lines.extend(f"- {point}" for point in expected_points)
                lines.append("")
            if result:
                status = STATUS_LABELS.get(result.status, STATUS_LABELS["unknown"])
                lines.append(f"**JEV 判断：** {status}　**得分：** {_score(result.score)} / 100")
                lines.append("")
                if result.answer_summary:
                    lines.extend([f"**回答摘要：** {result.answer_summary}", ""])
                if result.evidence:
                    lines.extend(["**原话证据：**", "", _quote(result.evidence), ""])
                if result.missing_points:
                    lines.extend(["**可补充要点：**", ""])
                    lines.extend(f"- {point}" for point in result.missing_points)
                    lines.append("")
                if result.suggested_answer:
                    lines.extend(["**口述优化示范：**", "", _quote(result.suggested_answer), ""])

    lines.extend(["## JEV 评分明细", ""])
    lines.extend([
        "| 评分项 | 得分 | 评价 |",
        "| --- | ---: | --- |",
        f"| 五维加权分 | {_score(report.overall_score)} / 100 | 各能力维度等权，JEV 独立综合分仅作交叉验证 |",
    ])
    for dimension in report.dimension_scores:
        lines.append(
            f"| {_table_cell(dimension.dimension)} | {_score(dimension.score)} / 100 | {_table_cell(dimension.comment or '—')} |"
        )
    if jev:
        for index, result in enumerate(report.question_results, 1):
            score = jev.scores.get(f"q{index}")
            confidence = f"置信度 {_score(score.confidence * 100)}%" if score and score.confidence else "—"
            status = STATUS_LABELS.get(result.status, STATUS_LABELS["unknown"])
            lines.append(
                f"| Q{index} · {_table_cell(result.question)} | {_score(result.score)} / 100 | {status}；{confidence} |"
            )
    lines.append("")
    if jev and jev.latency_ms is not None:
        lines.extend([f"JEV 累计响应时间：{_score(jev.latency_ms)} ms。", ""])

    lines.extend([f"## 面试对话记忆（完整转写，共 {len(transcript)} 条）", ""])
    if not transcript:
        lines.extend(["没有可用的语音转写记录。", ""])
    else:
        for entry in transcript:
            speaker = "候选人" if entry.role == "user" else "面试官"
            lines.extend([f"### {speaker} · {_timestamp(entry.ts)}", "", _quote(entry.text), ""])

    lines.extend(["---", "", "*本总结由本场面试归档、语音转写与 JEV 评价结果生成。*", ""])
    return "\n".join(lines)
