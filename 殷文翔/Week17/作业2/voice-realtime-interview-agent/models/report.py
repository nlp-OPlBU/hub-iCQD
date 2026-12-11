"""Interview evaluation report data models."""
from typing import Any, Literal, Optional, Union

from pydantic import BaseModel, Field

from .common import FlexibleModel
from .jev import JEVResult


class InterviewDimensionScore(BaseModel):
    dimension: str
    score: Optional[Union[int, float]] = None
    comment: Optional[str] = None


class InterviewQuestionResult(BaseModel):
    question: str
    category: str = ""
    status: str = "unknown"
    score: Optional[Union[int, float]] = None
    answer_summary: Optional[str] = None
    evidence: Optional[str] = None
    missing_points: list[str] = Field(default_factory=list)
    suggested_answer: Optional[str] = None


class InterviewEvaluationReport(FlexibleModel):
    overall_score: Optional[Union[int, float]] = None
    model_overall_score: Optional[Union[int, float]] = None
    dimension_scores: list[InterviewDimensionScore] = Field(default_factory=list)
    question_results: list[InterviewQuestionResult] = Field(default_factory=list)
    summary: Optional[str] = None
    strengths: list[str] = Field(default_factory=list)
    improvements: list[str] = Field(default_factory=list)
    recommendation: Optional[str] = None
    next_steps: list[str] = Field(default_factory=list)
    advice_status: Optional[Literal["ready", "unavailable", "failed"]] = None
    advice_error: Optional[str] = None
    advice_model: Optional[str] = None
    advice_generated_at: Optional[str] = None
    jev: Optional[JEVResult] = None


class LiveEvaluationSnapshot(FlexibleModel):
    ts: str
    sequence: int
    trigger: Literal["turn", "interval"]
    turn_count: int
    covered_count: int
    total_questions: int
    overall_score: Optional[Union[int, float]] = None
    dimension_scores: list[InterviewDimensionScore] = Field(default_factory=list)
    question_results: list[InterviewQuestionResult] = Field(default_factory=list)
    jev_available: bool = True
    jev_partial: bool = False
    jev_error: str = ""
    latency_ms: Optional[Union[int, float]] = None


class ArchivedEvaluationRecord(FlexibleModel):
    ts: Optional[str] = None
    answer: Optional[str] = None
    evaluation: dict[str, Any] = Field(default_factory=dict)

