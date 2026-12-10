"""Final interview evaluation orchestration (JEV scoring + post-interview advisor agent) and archive persistence."""
from models import (
    ArchivedSessionConfig,
    CandidateAdvice,
    EvaluateInterviewRequest,
    EvaluateInterviewResponse,
    InterviewArchiveMetadata,
    InterviewEvaluationReport,
    InterviewTranscriptEntry,
    JEVInterviewState,
    LiveScoreSnapshot,
)

from agent.base.jev_client import JEVClient
from agent.post_interview_advisor import PostInterviewAdvisorAgent
from agent.post_interview_evaluator import PostInterviewEvaluator
from config import JEV_MODEL, JEV_URL, POST_ADVICE_ENABLED, advice_openai_env, jev_api_key
from storage.archive import SessionArchive
from utils.time import now_iso
from .report import assemble_interview_report
from .summary import render_interview_summary


def _load_live_scores(archive: SessionArchive) -> list[LiveScoreSnapshot]:
    raw_records = archive.read_jsonl("live_evaluations.jsonl", LiveScoreSnapshot)
    snapshots = []
    for item in raw_records:
        try:
            snapshots.append(LiveScoreSnapshot.model_validate(item))
        except Exception:
            continue
    return snapshots


def _generate_post_advice(
    *,
    archive: SessionArchive,
    config: ArchivedSessionConfig,
    transcript: list[InterviewTranscriptEntry],
    report: InterviewEvaluationReport,
    live_scores: list[LiveScoreSnapshot],
) -> CandidateAdvice:
    if not POST_ADVICE_ENABLED:
        return CandidateAdvice(available=False, error="已通过配置关闭面试后建议 Agent")
    api_key, base_url, model = advice_openai_env()
    advisor = PostInterviewAdvisorAgent(model=model, api_key=api_key, base_url=base_url)
    return advisor.generate_advice(
        title=config.title or "模拟面试",
        role_summary=archive.read_text("role_summary.txt"),
        job_description=archive.read_text("job_description.txt"),
        candidate_resume=archive.read_text("resume.txt"),
        evaluation_criteria=config.evaluation_criteria,
        questions=config.questions,
        transcript=transcript,
        report=report,
        live_scores=live_scores,
    )


def evaluate_interview(request: EvaluateInterviewRequest) -> EvaluateInterviewResponse:
    try:
        archive = SessionArchive(request.session_id)
    except ValueError as exc:
        raise ValueError("session not found") from exc
    if not archive.exists():
        raise ValueError("session not found")

    # 归档是评估输入与结果的唯一持久来源；锁覆盖缓存检查到写回，避免并发重复计分与重复生成建议。
    with archive.exclusive():
        report = archive.read_json("report.json", model_type=InterviewEvaluationReport)
        transcript = [
            InterviewTranscriptEntry.model_validate(item)
            for item in archive.read_json("transcript.json", [])
        ]
        live_scores = _load_live_scores(archive)
        config = archive.read_json("session_config.json", model_type=ArchivedSessionConfig)

        if report is None:
            metadata = archive.read_json("metadata.json", model_type=InterviewArchiveMetadata)
            if metadata is None or metadata.status not in ("completed", "failed"):
                raise ValueError("interview has not finished")
            if config is None:
                raise ValueError("session archive configuration not found")
            if not transcript:
                raise ValueError("no transcript recorded for this session")

            evaluator = PostInterviewEvaluator(
                client=JEVClient(url=JEV_URL, model=JEV_MODEL),
                api_key=jev_api_key(),
            )
            result = evaluator.evaluate(
                state=JEVInterviewState(
                    job_description=archive.read_text("job_description.txt"),
                    candidate_resume=archive.read_text("resume.txt"),
                    evaluation_criteria=config.evaluation_criteria,
                    transcript=transcript,
                ),
                questions=config.questions,
            )
            report = assemble_interview_report(
                config.questions,
                result,
                live_scores=live_scores,
            )
            report.advice = _generate_post_advice(
                archive=archive,
                config=config,
                transcript=transcript,
                report=report,
                live_scores=live_scores,
            )
            archive.write_json("report.json", report)
            archive.update_metadata(
                report_generated_at=now_iso(),
                overall_score=report.overall_score,
                report_available=True,
            )

        config = config or ArchivedSessionConfig()
        # 兼容历史旧版 report.json：重建五维加权分并补齐缺失的 live_scores / advice。
        updated = False
        if (
            report.model_overall_score is None
            and report.jev is not None
            and report.jev.scores.get("overall") is not None
        ):
            report = assemble_interview_report(
                config.questions,
                report.jev,
                live_scores=live_scores or report.live_scores,
                advice=report.advice,
            )
            updated = True
        if live_scores and not report.live_scores:
            report.live_scores = live_scores
            updated = True
        if report.advice is None and POST_ADVICE_ENABLED and transcript:
            report.advice = _generate_post_advice(
                archive=archive,
                config=config,
                transcript=transcript,
                report=report,
                live_scores=report.live_scores or live_scores,
            )
            updated = True
        if updated:
            archive.write_json("report.json", report)
            archive.update_metadata(overall_score=report.overall_score)

        metadata = archive.read_json("metadata.json", model_type=InterviewArchiveMetadata) or InterviewArchiveMetadata(
            session_id=archive.id,
            created_at="",
            updated_at="",
        )
        archive.write_text("summary.md", render_interview_summary(
            metadata=metadata,
            config=config,
            job_description=archive.read_text("job_description.txt"),
            role_summary=archive.read_text("role_summary.txt"),
            transcript=transcript,
            report=report,
        ))
    return EvaluateInterviewResponse(answers=report, turn_count=len(transcript))
