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


class InterviewMinuteScore(BaseModel):
    elapsed_seconds: int
    status: Literal["scored", "insufficient_evidence", "unavailable"]
    score: Optional[float] = None


class InterviewAdvice(BaseModel):
    evidence: str = Field(min_length=1, max_length=200)
    observation: str = Field(min_length=1, max_length=250)
    practice: str = Field(min_length=1, max_length=300)


class InterviewAdviceOutput(BaseModel):
    suggestions: list[InterviewAdvice] = Field(max_length=3)


class InterviewEvaluationReport(FlexibleModel):
    overall_score: Optional[Union[int, float]] = None
    model_overall_score: Optional[Union[int, float]] = None
    dimension_scores: list[InterviewDimensionScore] = Field(default_factory=list)
    question_results: list[InterviewQuestionResult] = Field(default_factory=list)
    jev: Optional[JEVResult] = None
    minute_scores: list[InterviewMinuteScore] = Field(default_factory=list)
    advice: list[InterviewAdvice] = Field(default_factory=list)
    advice_status: Literal["pending", "ready", "insufficient_evidence", "unavailable"] = "pending"


class ArchivedEvaluationRecord(FlexibleModel):
    ts: Optional[str] = None
    answer: Optional[str] = None
    evaluation: dict[str, Any] = Field(default_factory=dict)

