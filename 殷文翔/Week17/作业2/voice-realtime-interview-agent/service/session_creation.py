"""Creation of realtime voice interview and coaching sessions."""
from agent.interview_coach_prompt import (
    COACHING_DEFAULT_CLOSING,
    COACHING_TRACKS,
    build_coaching_instructions,
    default_coaching_opening,
)
from agent.realtime_interviewer_prompt import build_instructions
from models import (
    ArchivedSessionConfig,
    CreateVoiceSessionRequest,
    CreateVoiceSessionResponse,
    DuplexSessionConfig,
    InterviewArchiveMetadata,
    InterviewEvaluationReport,
    InterviewQuestion,
)

from config import env_api_key
from storage.archive import SessionArchive, new_session_id
from .session import STATE


WEAK_QUESTION_STATUSES = {"partial", "insufficient_evidence", "unanswered"}


def _resolve_coaching_title(track: str, raw_title: str) -> str:
    track_title = COACHING_TRACKS[track]["title"]
    clean_title = str(raw_title or "").strip()
    if not clean_title or clean_title in ("模拟面试", track_title):
        return track_title
    if clean_title.startswith(track_title):
        return clean_title
    return f"{track_title} · {clean_title}"


def _interview_review_context(
    report: InterviewEvaluationReport,
    config: ArchivedSessionConfig,
    focus_summary: str,
) -> str:
    overall = f"{report.overall_score:g}/100" if report.overall_score is not None else "暂无"
    lines = [f"面试综合分：{overall}"]
    dimensions = sorted(
        (item for item in report.dimension_scores if item.score is not None),
        key=lambda item: item.score,
    )
    if dimensions:
        lines.append("低分维度：" + "、".join(f"{item.dimension}（{item.score:g}/100）" for item in dimensions[:2]))

    weak_questions = sorted(
        (
            item for item in report.question_results
            if item.status in WEAK_QUESTION_STATUSES or (item.score is not None and item.score < 75)
        ),
        key=lambda item: item.score if item.score is not None else float("inf"),
    )
    if weak_questions:
        archived_points = {
            (item.question, item.category): item.expected_points
            for item in config.questions if isinstance(item, InterviewQuestion)
        }
        for item in weak_questions[:4]:
            score = f"{item.score:g}/100" if item.score is not None else "暂无分数"
            lines.append(f"薄弱问题：{item.question}（{item.status}，{score}）")
            if item.missing_points:
                lines.append("  可补充要点：" + "；".join(item.missing_points))
            expected_points = archived_points.get((item.question, item.category))
            if not item.category:
                expected_points = next(
                    (points for (question, _), points in archived_points.items() if question == item.question), []
                )
            if expected_points:
                lines.append("  参考要点：" + "；".join(expected_points))

    if report.improvements:
        lines.append("改进建议：" + "；".join(report.improvements))
    if report.next_steps:
        lines.append("后续练习：" + "；".join(report.next_steps))
    if focus_summary:
        lines.append(f"学员想重点练习：{focus_summary}")
    return "\n".join(lines)


def create_voice_session(request: CreateVoiceSessionRequest) -> CreateVoiceSessionResponse:
    api_key = request.api_key.strip() or env_api_key()
    if not api_key or api_key.lower() == "xxx":
        raise ValueError("请在环境变量或项目根目录 .env 中配置豆包语音的 DOUBAO_API_KEY。")

    if request.session_mode == "coaching":
        track = request.coaching_track or "technical"
        if track not in COACHING_TRACKS:
            raise ValueError("不支持的辅导方向，请选择技术面或非技术面")

        source_id = request.source_interview_id.strip()
        focus_summary = request.coaching_focus_summary.strip()
        requested_topic = request.topic.strip()
        job_description = request.job_description.strip()
        resume_text = request.resume.strip()
        title = request.title.strip()
        interview_review_context = ""
        if source_id:
            source = SessionArchive(source_id)
            metadata = source.read_json("metadata.json", model_type=InterviewArchiveMetadata)
            if not source.exists() or metadata is None:
                raise ValueError("原面试档案不存在或无法读取")
            source_config = source.read_json(
                "session_config.json", default=ArchivedSessionConfig(), model_type=ArchivedSessionConfig,
            )
            if metadata.session_mode == "coaching" or source_config.session_mode == "coaching":
                raise ValueError("请选择模拟面试档案作为辅导来源")
            job_description = job_description or source.read_text("job_description.txt").strip()
            resume_text = resume_text or source.read_text("resume.txt").strip()
            if title in ("", "模拟面试"):
                title = (metadata.title or "").strip()
            report = source.read_json(
                "report.json", default=InterviewEvaluationReport(), model_type=InterviewEvaluationReport,
            )
            interview_review_context = _interview_review_context(report, source_config, focus_summary)
            if requested_topic and requested_topic != job_description:
                interview_review_context += f"\n本场主题：{requested_topic}"

        archive_id = new_session_id()
        topic = requested_topic or job_description
        coaching_job_description = (job_description or topic) if source_id else topic
        raw_job_title = "" if title in ("", "模拟面试", COACHING_TRACKS[track]["title"]) else title
        session_title = _resolve_coaching_title(track, title)
        source_link = {"source_interview_id": source_id} if source_id else {}
        opening = request.opening.strip() or default_coaching_opening(
            track,
            job_title=raw_job_title,
            job_description=coaching_job_description,
            candidate_resume=resume_text,
            interview_review_context=interview_review_context,
        )
        closing = request.closing.strip() or COACHING_DEFAULT_CLOSING
        instructions = build_coaching_instructions(
            track,
            job_title=raw_job_title,
            job_description=coaching_job_description,
            candidate_resume=resume_text,
            opening=opening,
            closing=closing,
            interview_review_context=interview_review_context,
        )

        archive = SessionArchive.create(archive_id, {
            "status": "starting",
            "session_mode": "coaching",
            "coaching_track": track,
            "title": session_title,
            "question_count": 0,
            **source_link,
        })
        if coaching_job_description:
            archive.write_text("job_description.txt", coaching_job_description)
        if resume_text:
            archive.write_text("resume.txt", resume_text)
        archive.write_json("session_config.json", ArchivedSessionConfig(
            session_mode="coaching",
            coaching_track=track,
            title=session_title,
            questions=[],
            evaluation_criteria="",
            **source_link,
        ))

        config_data = request.model_dump(mode="python", exclude={"api_key"})
        config_data.update(
            api_key=api_key,
            archive_id=archive_id,
            session_mode="coaching",
            coaching_track=track,
            title=session_title,
            topic=topic,
            resume=resume_text,
            source_interview_id=source_id,
            coaching_focus_summary=focus_summary,
            questions=[],
            opening=opening,
            closing=closing,
            instructions=instructions,
        )
        session_config = DuplexSessionConfig.model_validate(config_data)
        session = STATE.create(session_config)
        return CreateVoiceSessionResponse(session_id=session.id, has_env_key=bool(env_api_key()))

    archive_id = request.archive_id.strip()
    if archive_id:
        archive = SessionArchive(archive_id)
        if not archive.exists():
            raise ValueError("面试准备档案不存在，请重新准备面试")
        metadata = archive.read_json("metadata.json", {}) or {}
        if metadata.get("status") != "prepared":
            raise ValueError("该面试方案已经开始过，请重新准备后再开始")
    else:
        archive_id = new_session_id()
        archive = SessionArchive.create(archive_id, {"status": "starting"})

    archived_topic = archive.read_text("job_description.txt").strip()
    archived_resume = archive.read_text("resume.txt").strip()
    topic = request.topic.strip() or request.job_description.strip() or archived_topic
    resume_text = request.resume.strip() or archived_resume
    question_payloads = [
        item.model_dump(mode="json", exclude_unset=True) if hasattr(item, "model_dump") else item
        for item in request.questions
    ]
    questions = [
        item for item in question_payloads
        if (item.get("question") if isinstance(item, dict) else item)
    ]
    instructions = build_instructions(
        topic,
        questions,
        request.agent_role.strip(),
        request.opening.strip(),
        request.closing.strip(),
        candidate_resume=resume_text,
    )
    # 用户填写的密钥只传给当前内存会话；归档配置仅保存不含密钥的会话参数。
    config_data = request.model_dump(mode="python", exclude={"api_key"})
    config_data.update(
        api_key=api_key,
        archive_id=archive_id,
        session_mode="interview",
        coaching_track=None,
        topic=topic,
        resume=resume_text,
        questions=questions,
        instructions=instructions,
    )
    session_config = DuplexSessionConfig.model_validate(config_data)

    if topic:
        archive.write_text("job_description.txt", topic)
    if resume_text:
        archive.write_text("resume.txt", resume_text)
    archive.write_text("evaluation_criteria.txt", request.evaluation_criteria)
    archive.write_json("session_config.json", ArchivedSessionConfig(
        session_mode="interview",
        coaching_track=None,
        title=request.title or "模拟面试",
        questions=questions,
        evaluation_criteria=request.evaluation_criteria,
    ))
    archive.update_metadata(
        status="starting",
        session_mode="interview",
        coaching_track=None,
        title=request.title or "模拟面试",
        question_count=len(questions),
    )
    session = STATE.create(session_config)
    return CreateVoiceSessionResponse(session_id=session.id, has_env_key=bool(env_api_key()))
