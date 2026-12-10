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

    live_scores = [
        item for item in (report.live_scores or [])
        if item.available and not item.skipped and item.overall_score is not None
    ]
    if live_scores:
        lines.extend(["## 面试过程分钟级实时打分轨迹", ""])
        lines.extend([
            "| 轮次 | 已进行时长 | 累计对话条数 | 五维实时分 | 较上次变化 | 耗时 |",
            "| --- | --- | ---: | ---: | ---: | ---: |",
        ])
        for item in live_scores:
            delta_str = "—"
            if item.delta is not None:
                sign = "+" if float(item.delta) > 0 else ""
                delta_str = f"{sign}{_score(item.delta)}"
            latency_str = f"{_score(item.latency_ms)} ms" if item.latency_ms is not None else "—"
            lines.append(
                f"| 第 {item.round_index} 次 | {_duration(item.elapsed_seconds)} | {item.turn_count} | "
                f"{_score(item.overall_score)} / 100 | {delta_str} | {latency_str} |"
            )
        lines.append("")

    advice = report.advice
    if advice is not None:
        lines.extend(["## 面试复盘与候选人提升建议（建议 Agent）", ""])
        if not advice.available:
            lines.extend([f"> 建议 Agent 暂不可用：{advice.error or '未生成建议'}", ""])
        else:
            if advice.overall_summary:
                lines.extend(["### 总体复盘", "", _quote(advice.overall_summary), ""])
            if advice.strengths:
                lines.extend(["### 表现亮点", ""])
                lines.extend(f"- {item}" for item in advice.strengths)
                lines.append("")
            if advice.weaknesses:
                lines.extend(["### 核心待改进点", ""])
                lines.extend(f"- {item}" for item in advice.weaknesses)
                lines.append("")
            if advice.pacing_feedback:
                lines.extend(["### 过程节奏与状态复盘", "", advice.pacing_feedback, ""])
            if advice.dimension_advice:
                lines.extend([
                    "### 能力维度诊断与建议",
                    "",
                    "| 维度 | 得分 | 现状诊断 | 改进建议 |",
                    "| --- | ---: | --- | --- |",
                ])
                for item in advice.dimension_advice:
                    lines.append(
                        f"| {_table_cell(item.dimension)} | {_score(item.current_score)} | "
                        f"{_table_cell(item.diagnosis)} | {_table_cell(item.suggestion)} |"
                    )
                lines.append("")
            if advice.question_advice:
                lines.extend(["### 逐题优化建议", ""])
                for item in advice.question_advice:
                    status = STATUS_LABELS.get(item.status, STATUS_LABELS["unknown"])
                    lines.extend([f"#### Q{item.question_index} · {status}", "", _quote(item.question), ""])
                    if item.evidence_quote:
                        lines.extend([f"- **回答证据**：{item.evidence_quote}"])
                    if item.missing_points:
                        lines.extend([f"- **可补充要点**：{'、'.join(item.missing_points)}"])
                    if item.improvement_tip:
                        lines.extend([f"- **优化思路**：{item.improvement_tip}"])
                    lines.append("")
            if advice.action_plan:
                priority_labels = {"high": "高", "medium": "中", "low": "低"}
                lines.extend([
                    "### 短期行动计划",
                    "",
                    "| 优先级 | 重点方向 | 练习动作 | 预期效果 |",
                    "| --- | --- | --- | --- |",
                ])
                for item in advice.action_plan:
                    lines.append(
                        f"| {priority_labels.get(item.priority, item.priority)} | "
                        f"{_table_cell(item.focus_area)} | {_table_cell(item.action)} | "
                        f"{_table_cell(item.expected_outcome)} |"
                    )
                lines.append("")
            if advice.closing_encouragement:
                lines.extend([_quote(advice.closing_encouragement), ""])

    lines.extend([f"## 面试对话记忆（完整转写，共 {len(transcript)} 条）", ""])
    if not transcript:
        lines.extend(["没有可用的语音转写记录。", ""])
    else:
        for entry in transcript:
            speaker = "候选人" if entry.role == "user" else "面试官"
            lines.extend([f"### {speaker} · {_timestamp(entry.ts)}", "", _quote(entry.text), ""])

    lines.extend(["---", "", "*本总结由本场面试归档、语音转写与 JEV 评价结果生成。*", ""])
    return "\n".join(lines)
