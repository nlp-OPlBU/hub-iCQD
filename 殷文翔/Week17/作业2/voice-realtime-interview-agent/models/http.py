"""Typed request and response bodies for the HTTP API."""
from typing import Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .interview import InterviewPlan, InterviewQuestion
from .report import InterviewEvaluationReport


class APIRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class APIResponse(BaseModel):
    ok: bool = True


class APIErrorResponse(APIResponse):
    ok: Literal[False] = False
    error: str


class PromptResponse(APIResponse):
    text: str


class UploadedImage(APIRequest):
    filename: str = ""
    mime_type: Literal["image/png", "image/jpeg", "image/webp"]
    content_base64: str = Field(min_length=1)


class UploadedDocument(APIRequest):
    filename: str = Field(min_length=1)
    content_base64: str = Field(min_length=1)


class ParseDocumentRequest(UploadedDocument):
    pass


class ParseDocumentResponse(APIResponse):
    text: str


class PrepareInterviewRequest(APIRequest):
    job_description: str = Field(default="", max_length=60_000)
    resume: str = Field(default="", max_length=60_000)
    title: str = Field(default="", max_length=200)
    resume_document: Optional[UploadedDocument] = None
    resume_images: list[UploadedImage] = Field(default_factory=list, max_length=4)
    job_screenshots: list[UploadedImage] = Field(default_factory=list, max_length=4)
    technical_question_count: int = Field(ge=0, le=10)
    nontechnical_question_count: int = Field(ge=0, le=10)
    difficulty: Literal["easy", "medium", "hard"] = "medium"

    @model_validator(mode="after")
    def validate_preparation(self):
        if not self.job_description.strip() and not self.job_screenshots:
            raise ValueError("请先填写岗位信息或上传岗位截图")
        if not self.resume.strip() and not self.resume_document and not self.resume_images:
            raise ValueError("请先上传简历文件或图片")
        if self.resume_document and self.resume_images:
            raise ValueError("简历文件和简历图片不能同时上传")
        total = self.technical_question_count + self.nontechnical_question_count
        if not 1 <= total <= 20:
            raise ValueError("技术与非技术题合计需设置为 1–20 道")
        if self.resume_document:
            filename = self.resume_document.filename.lower()
            if not filename.endswith((".txt", ".md", ".text", ".docx", ".pdf")):
                raise ValueError("简历文件格式不支持")
        for image in self.resume_images:
            if image.filename and not image.filename.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                raise ValueError("简历图片格式不支持")
        return self


class PrepareInterviewResponse(APIResponse):
    preparation_id: str
    plan: InterviewPlan


class CreateVoiceSessionRequest(APIRequest):
    api_key: str = ""
    archive_id: str = ""
    session_mode: Literal["interview", "coaching"] = "interview"
    coaching_track: Optional[Literal["technical", "non_technical"]] = None
    source_interview_id: str = ""
    coaching_focus_summary: str = ""
    enable_live_evaluation: bool = True
    topic: str = ""
    job_description: str = ""
    title: str = "模拟面试"
    resume: str = ""
    evaluation_criteria: str = ""
    questions: list[Union[InterviewQuestion, str]] = Field(default_factory=list)
    opening: str = ""
    closing: str = ""
    agent_role: str = ""
    voice: Optional[str] = None
    speed: int = 0
    loudness: int = 0
    dialog_id: Optional[str] = None

    @model_validator(mode="after")
    def validate_session_mode(self):
        if self.session_mode == "coaching" and self.coaching_track is None:
            self.coaching_track = "technical"
        return self


class CreateVoiceSessionResponse(APIResponse):
    session_id: str
    has_env_key: bool


class SessionRequest(APIRequest):
    session_id: str = Field(min_length=1)


class AudioRequest(SessionRequest):
    audio: str = Field(min_length=1)


class MuteRequest(SessionRequest):
    muted: bool


class TextRequest(SessionRequest):
    text: str = Field(min_length=1)


class PromptRequest(SessionRequest):
    kind: Literal["nudge", "goodbye", "timeout"]


class CloseSessionRequest(SessionRequest):
    reason: str = "client"


class EvaluateInterviewRequest(SessionRequest):
    pass


class EvaluateInterviewResponse(APIResponse):
    answers: InterviewEvaluationReport
    turn_count: int


class GenerateAdviceRequest(SessionRequest):
    force: bool = False


class GenerateAdviceResponse(APIResponse):
    answers: InterviewEvaluationReport
    turn_count: int
