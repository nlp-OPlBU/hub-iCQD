"""Final interview evaluation orchestration and archive persistence."""
import logging

from models import (
    ArchivedSessionConfig,
    EvaluateInterviewRequest,
    EvaluateInterviewResponse,
    InterviewArchiveMetadata,
    InterviewEvaluationReport,
    InterviewTranscriptEntry,
    JEVInterviewState,
)

from models.report import InterviewMinuteScore
from agent.base.jev_client import JEVClient
from agent.base.llm_client import LLMClient
from agent.post_interview_coach import PostInterviewCoach
from agent.post_interview_evaluator import PostInterviewEvaluator
from config import JEV_MODEL, JEV_URL, jev_api_key, openai_env
from storage.archive import SessionArchive
from utils.time import now_iso
from .report import assemble_interview_report
from .summary import render_interview_summary


def _add_interview_advice(report, job_description, transcript):
    api_key, base_url, model = openai_env()
    coach = PostInterviewCoach(LLMClient(model=model, api_key=api_key, base_url=base_url, timeout=20))
    try:
        report.advice = coach.generate(
            job_description=job_description,
            transcript=transcript,
            question_results=report.question_results,
        )
    except Exception as exc:
        # 建议服务独立失败时，已保存的 JEV 报告仍可以查看，并允许再次请求。
        logging.getLogger(__name__).warning("面试建议生成失败：%s", type(exc).__name__)
        report.advice_status = "unavailable"
    else:
        report.advice_status = "ready" if report.advice else "insufficient_evidence"


def evaluate_interview(request: EvaluateInterviewRequest) -> EvaluateInterviewResponse:
    try:
        archive = SessionArchive(request.session_id)
    except ValueError as exc:
        raise ValueError("session not found") from exc
    if not archive.exists():
        raise ValueError("session not found")

    # 归档是评估输入与结果的唯一持久来源；锁覆盖缓存检查到写回，避免并发重复计分。
    with archive.exclusive():
        report = archive.read_json("report.json", model_type=InterviewEvaluationReport)
        transcript = [
            InterviewTranscriptEntry.model_validate(item)
            for item in archive.read_json("transcript.json", [])
        ]
        job_description = archive.read_text("job_description.txt")
        if report is None:
            metadata = archive.read_json("metadata.json", model_type=InterviewArchiveMetadata)
            if metadata is None or metadata.status not in ("completed", "failed"):
                raise ValueError("interview has not finished")
            config = archive.read_json("session_config.json", model_type=ArchivedSessionConfig)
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
                    job_description=job_description,
                    candidate_resume=archive.read_text("resume.txt"),
                    evaluation_criteria=config.evaluation_criteria,
                    transcript=transcript,
                ),
                questions=config.questions,
            )
            report = assemble_interview_report(config.questions, result)
            archive.write_json("report.json", report)
            archive.update_metadata(
                report_generated_at=now_iso(),
                overall_score=report.overall_score,
                report_available=True,
            )
        config = archive.read_json("session_config.json", model_type=ArchivedSessionConfig) or ArchivedSessionConfig()
        # Reports written before the programmatic aggregate was introduced stored
        # JEV's independent overall score in `overall_score`. Rebuild those reports
        # from their saved dimension scores so history uses the same aggregation.
        if (
            report.model_overall_score is None
            and report.jev is not None
            and report.jev.scores.get("overall") is not None
        ):
            rebuilt = assemble_interview_report(config.questions, report.jev)
            report = report.model_copy(update={
                "overall_score": rebuilt.overall_score,
                "model_overall_score": rebuilt.model_overall_score,
                "dimension_scores": rebuilt.dimension_scores,
                "question_results": rebuilt.question_results,
            })
            archive.write_json("report.json", report)
            archive.update_metadata(overall_score=report.overall_score)

        minute_scores = [
            InterviewMinuteScore.model_validate(item)
            for item in archive.read_jsonl("minute_scores.jsonl", InterviewMinuteScore)
        ]
        report_changed = report.minute_scores != minute_scores
        if report_changed:
            report.minute_scores = minute_scores
        if report.advice_status in ("pending", "unavailable"):
            _add_interview_advice(report, job_description, transcript)
            report_changed = True
        if report_changed:
            archive.write_json("report.json", report)

        metadata = archive.read_json("metadata.json", model_type=InterviewArchiveMetadata) or InterviewArchiveMetadata(
            session_id=archive.id,
            created_at="",
            updated_at="",
        )
        archive.write_text("summary.md", render_interview_summary(
            metadata=metadata,
            config=config,
            job_description=job_description,
            role_summary=archive.read_text("role_summary.txt"),
            transcript=transcript,
            report=report,
        ))
    return EvaluateInterviewResponse(answers=report, turn_count=len(transcript))
