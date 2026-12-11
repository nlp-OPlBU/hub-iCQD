"""Post-interview AI coaching advice orchestration and archive caching."""
from agent.base.llm_client import LLMClient
from agent.post_interview_advisor import PostInterviewAdviceOutput, PostInterviewAdvisorAgent
from config import openai_env
from models import (
    ArchivedSessionConfig,
    EvaluateInterviewRequest,
    GenerateAdviceRequest,
    GenerateAdviceResponse,
    InterviewArchiveMetadata,
    InterviewDimensionScore,
    InterviewEvaluationReport,
    InterviewQuestionResult,
    InterviewTranscriptEntry,
)
from storage.archive import SessionArchive
from utils.time import now_iso

from .evaluation import evaluate_interview
from .summary import render_interview_summary


def _clean_list(items) -> list[str]:
    result = []
    for item in items or []:
        text = str(item or "").strip()
        if text:
            result.append(text)
    return result


def _merge_advice_into_report(
    report: InterviewEvaluationReport,
    advice: PostInterviewAdviceOutput,
    *,
    model_name: str,
    generated_at: str,
) -> InterviewEvaluationReport:
    """Merge coaching prose onto a JEV report without altering any JEV score or status."""
    comment_by_dimension = {
        str(item.dimension or "").strip(): str(item.comment or "").strip()
        for item in advice.dimension_comments
        if str(item.dimension or "").strip() and str(item.comment or "").strip()
    }
    updated_dimensions = [
        InterviewDimensionScore(
            dimension=item.dimension,
            score=item.score,
            comment=comment_by_dimension.get(item.dimension.strip(), item.comment),
        )
        for item in report.dimension_scores
    ]

    advice_by_index = {item.question_index: item for item in advice.question_advices}
    updated_questions = []
    for index, item in enumerate(report.question_results, 1):
        q_advice = advice_by_index.get(index)
        if q_advice is None:
            updated_questions.append(item.model_copy())
            continue
        evidence = str(q_advice.evidence or "").strip()
        if item.status in ("not_asked", "unanswered"):
            evidence = ""
        updated_questions.append(
            InterviewQuestionResult(
                question=item.question,
                category=item.category,
                status=item.status,
                score=item.score,
                answer_summary=str(q_advice.answer_summary or "").strip() or None,
                evidence=evidence or None,
                missing_points=_clean_list(q_advice.missing_points),
                suggested_answer=str(q_advice.suggested_answer or "").strip() or None,
            )
        )

    return report.model_copy(
        update={
            "dimension_scores": updated_dimensions,
            "question_results": updated_questions,
            "summary": str(advice.summary or "").strip() or None,
            "strengths": _clean_list(advice.strengths),
            "improvements": _clean_list(advice.improvements),
            "next_steps": _clean_list(advice.next_steps),
            "recommendation": str(advice.recommendation or "").strip() or None,
            "advice_status": "ready",
            "advice_error": None,
            "advice_model": model_name,
            "advice_generated_at": generated_at,
        }
    )


def generate_interview_advice(request: GenerateAdviceRequest) -> GenerateAdviceResponse:
    """Generate and cache structured post-interview coaching advice for one archive."""
    try:
        archive = SessionArchive(request.session_id)
    except ValueError as exc:
        raise ValueError("session not found") from exc
    if not archive.exists():
        raise ValueError("session not found")

    with archive.exclusive():
        metadata = archive.read_json("metadata.json", model_type=InterviewArchiveMetadata)
        if metadata is None or metadata.status not in ("completed", "failed"):
            raise ValueError("interview has not finished")
        config = archive.read_json("session_config.json", model_type=ArchivedSessionConfig)
        if config is None:
            raise ValueError("session archive configuration not found")
        if metadata.session_mode == "coaching" or config.session_mode == "coaching":
            raise ValueError("技巧辅导会话无需生成面试评分建议")
        transcript = [
            InterviewTranscriptEntry.model_validate(item)
            for item in archive.read_json("transcript.json", [])
        ]
        if not transcript:
            raise ValueError("no transcript recorded for this session")

        report = archive.read_json("report.json", model_type=InterviewEvaluationReport)
        if report is None:
            # 复用可重入锁先生成 JEV 客观评分，确保建议完全基于 JEV 结果。
            report = evaluate_interview(EvaluateInterviewRequest(session_id=request.session_id)).answers

        if report.advice_status == "ready" and not request.force:
            return GenerateAdviceResponse(answers=report, turn_count=len(transcript))

        api_key, base_url, model = openai_env()
        if not api_key:
            updated_report = report.model_copy(
                update={
                    "advice_status": "unavailable",
                    "advice_error": "未配置 OPENAI_API_KEY，无法生成面试建议",
                }
            )
            archive.write_json("report.json", updated_report)
            archive.update_metadata(advice_available=False)
            return GenerateAdviceResponse(answers=updated_report, turn_count=len(transcript))

        try:
            advisor = PostInterviewAdvisorAgent(
                llm_client=LLMClient(model=model, api_key=api_key, base_url=base_url),
            )
            advice_output = advisor.generate_advice(
                job_description=archive.read_text("job_description.txt"),
                candidate_resume=archive.read_text("resume.txt"),
                questions=config.questions,
                transcript=transcript,
                report=report,
            )
            generated_at = now_iso()
            updated_report = _merge_advice_into_report(
                report,
                advice_output,
                model_name=model,
                generated_at=generated_at,
            )
            archive.write_json("report.json", updated_report)
            archive.update_metadata(
                advice_available=True,
                advice_generated_at=generated_at,
            )
        except Exception as exc:
            updated_report = report.model_copy(
                update={
                    "advice_status": "failed",
                    "advice_error": str(exc) or "生成面试建议失败",
                }
            )
            archive.write_json("report.json", updated_report)
            archive.update_metadata(advice_available=False)
            return GenerateAdviceResponse(answers=updated_report, turn_count=len(transcript))

        refreshed_metadata = archive.read_json("metadata.json", model_type=InterviewArchiveMetadata) or metadata
        archive.write_text(
            "summary.md",
            render_interview_summary(
                metadata=refreshed_metadata,
                config=config,
                job_description=archive.read_text("job_description.txt"),
                role_summary=archive.read_text("role_summary.txt"),
                transcript=transcript,
                report=updated_report,
            ),
        )
        return GenerateAdviceResponse(answers=updated_report, turn_count=len(transcript))
