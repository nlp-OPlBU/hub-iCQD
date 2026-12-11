"""Interview preparation and question data models."""
from typing import Literal, Optional, Union

from pydantic import BaseModel, Field


class InterviewQuestion(BaseModel):
    """单道生成题及其内部考察点、回答覆盖参考项。"""
    question: str
    category: Literal["technical", "non_technical"]
    focus: str
    expected_points: list[str]


class InterviewPlan(BaseModel):
    """供前后端传递的岗位摘要、题目计划和评价维度结构。"""
    role_title: str
    role_summary: str
    questions: list[InterviewQuestion]
    evaluation_criteria: list[str]
    extracted_job_description: str = ""
    extracted_resume: str = ""


class InterviewPreparationRequest(BaseModel):
    job_title: str = ""
    technical_question_count: int = 0
    nontechnical_question_count: int = 0
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    resume_source: str = "pasted text"
    resume_images: list[str] = Field(default_factory=list)
    job_screenshots: list[str] = Field(default_factory=list)


class ArchivedSessionConfig(BaseModel):
    session_mode: Literal["interview", "coaching"] = "interview"
    coaching_track: Optional[Literal["technical", "non_technical"]] = None
    source_interview_id: Optional[str] = None
    title: str = "模拟面试"
    questions: list[Union[InterviewQuestion, str]] = Field(default_factory=list)
    evaluation_criteria: str = ""

