"""JEV request, provider response, and normalized result data models."""
from typing import Any, Literal, Optional, Union

from pydantic import BaseModel, Field

from .common import FlexibleModel
from .session import InterviewTranscriptEntry


class JEVQuestionDefinition(BaseModel):
    type: Literal["score", "choice"]
    instructions: str
    criteria: Union[list[str], dict[str, str]]


class JEVInterviewQuestion(BaseModel):
    """Normalized question passed through the two JEV evaluation stages."""
    index: int
    question: str
    focus: str = ""
    expected_points: list[str] = Field(default_factory=list)


class JEVInterviewState(BaseModel):
    job_description: str = ""
    candidate_resume: str = ""
    evaluation_criteria: str = ""
    transcript: list[InterviewTranscriptEntry] = Field(default_factory=list)
    question_answer_statuses: dict[str, str] = Field(default_factory=dict)


class JEVRequest(BaseModel):
    model: str
    state: JEVInterviewState
    questions: dict[str, JEVQuestionDefinition]


class JEVRawAnswer(FlexibleModel):
    type: Optional[Literal["score", "choice"]] = None
    score: Optional[Union[int, float]] = None
    choice: Optional[str] = None
    confidence: Optional[Union[int, float]] = None
    probabilities: Any = None


class JEVResponse(FlexibleModel):
    answers: dict[str, JEVRawAnswer] = Field(default_factory=dict)
    model: Optional[str] = None
    request_id: Optional[str] = None
    latency_ms: Optional[Union[int, float]] = None


class JEVNormalizedScore(BaseModel):
    score: Union[int, float]
    confidence: float = 0.0
    probabilities: Any = Field(default_factory=dict)


class JEVNormalizedAnswerStatus(BaseModel):
    status: Literal["answered", "partial", "unanswered", "not_asked", "insufficient_evidence"]
    confidence: float = 0.0
    probabilities: Any = Field(default_factory=dict)


class JEVStageResult(BaseModel):
    """Normalized output and request diagnostics from one JEV stage."""
    scores: dict[str, JEVNormalizedScore] = Field(default_factory=dict)
    answer_statuses: dict[str, JEVNormalizedAnswerStatus] = Field(default_factory=dict)
    errors: list[str] = Field(default_factory=list)
    request_ids: list[str] = Field(default_factory=list)
    latencies: list[Union[int, float]] = Field(default_factory=list)
    model: Optional[str] = None
    aborted: bool = False


class JEVResult(FlexibleModel):
    available: bool
    partial: bool = False
    model: Optional[str] = None
    request_id: str = ""
    request_ids: list[str] = Field(default_factory=list)
    scores: dict[str, JEVNormalizedScore] = Field(default_factory=dict)
    answer_statuses: dict[str, JEVNormalizedAnswerStatus] = Field(default_factory=dict)
    latency_ms: Optional[Union[int, float]] = None
    error: str = ""

