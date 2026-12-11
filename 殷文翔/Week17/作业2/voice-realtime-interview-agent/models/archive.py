"""Local interview archive metadata and history response models."""
from typing import Any, Optional, Union

from pydantic import Field

from .common import FlexibleModel
from .interview import InterviewPlan
from .report import ArchivedEvaluationRecord, InterviewEvaluationReport
from .session import InterviewTranscriptEntry


class InterviewArchiveMetadata(FlexibleModel):
    session_id: str
    created_at: str
    updated_at: str
    status: str = "preparing"
    session_mode: Optional[str] = None
    coaching_track: Optional[str] = None
    source_interview_id: Optional[str] = None
    title: Optional[str] = None
    role_summary: Optional[str] = None
    technical_question_count: Optional[int] = None
    nontechnical_question_count: Optional[int] = None
    difficulty: Optional[str] = None
    question_count: Optional[int] = None
    turn_count: Optional[int] = None
    started_at: Optional[str] = None
    prepared_at: Optional[str] = None
    ended_at: Optional[str] = None
    report_generated_at: Optional[str] = None
    advice_generated_at: Optional[str] = None
    duration_seconds: Optional[Union[int, float]] = None
    close_reason: Optional[str] = None
    usage: dict[str, Any] = Field(default_factory=dict)
    last_error: Optional[str] = None
    overall_score: Optional[Union[int, float]] = None
    report_available: Optional[bool] = None
    advice_available: Optional[bool] = None


class InterviewArchiveSummary(InterviewArchiveMetadata):
    files: list[str] = Field(default_factory=list)


class InterviewArchiveDetail(FlexibleModel):
    metadata: InterviewArchiveMetadata
    plan: Optional[InterviewPlan] = None
    transcript: list[InterviewTranscriptEntry] = Field(default_factory=list)
    live_evaluations: list[ArchivedEvaluationRecord] = Field(default_factory=list)
    report: Optional[InterviewEvaluationReport] = None
    files: list[str] = Field(default_factory=list)

