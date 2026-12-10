"""Interview evaluation report, live score snapshot, and post-interview advice models."""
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


class LiveScoreSnapshot(FlexibleModel):
    """面试期间按固定周期（默认 1 分钟）生成的实时阶段评分快照。"""
    round_index: int = 1
    ts: str = ""
    elapsed_seconds: int = 0
    turn_count: int = 0
    user_turn_count: int = 0
    available: bool = True
    skipped: bool = False
    overall_score: Optional[Union[int, float]] = None
    model_overall_score: Optional[Union[int, float]] = None
    delta: Optional[Union[int, float]] = None
    dimension_scores: list[InterviewDimensionScore] = Field(default_factory=list)
    confidence: Optional[float] = None
    latency_ms: Optional[Union[int, float]] = None
    model: Optional[str] = None
    error: str = ""


class DimensionAdvice(BaseModel):
    dimension: str = Field(description="能力维度名称，如岗位匹配度、专业能力、项目事实证据、回答结构、表达清晰度")
    current_score: Optional[Union[int, float]] = Field(default=None, description="该维度 JEV 得分（0-100）")
    diagnosis: str = Field(description="结合本场对话证据的现状诊断")
    suggestion: str = Field(description="具体可执行的改进建议")


class QuestionAdvice(BaseModel):
    question_index: int = Field(description="面试题序号，从 1 开始")
    question: str = Field(description="原面试题文本")
    status: str = Field(default="unknown", description="JEV 判定的回答状态")
    evidence_quote: str = Field(default="", description="引用候选人回答中的关键原话，或说明缺失情况")
    missing_points: list[str] = Field(default_factory=list, description="对照参考要点遗漏的关键点")
    improvement_tip: str = Field(description="该题如何优化回答结构与内容，给出简明示范思路")


class ActionPlanItem(BaseModel):
    priority: Literal["high", "medium", "low"] = Field(description="优先级：high / medium / low")
    focus_area: str = Field(description="重点提升方向")
    action: str = Field(description="具体可执行的练习动作")
    expected_outcome: str = Field(description="完成练习后预期达到的面试表现")


class CandidateAdvicePayload(BaseModel):
    """建议 Agent 的结构化输出 schema（供 OpenAI Agents SDK output_type 使用）。"""
    overall_summary: str = Field(description="2-3 句话的总体复盘点评，客观温和且基于证据")
    strengths: list[str] = Field(default_factory=list, description="2-4 条表现亮点，需结合具体回答证据")
    weaknesses: list[str] = Field(default_factory=list, description="2-4 条核心待改进点，优先对应低分维度与薄弱题目")
    pacing_feedback: str = Field(default="", description="结合面试过程分钟级实时打分轨迹的节奏与状态反馈")
    dimension_advice: list[DimensionAdvice] = Field(default_factory=list, description="针对各能力维度（尤其是薄弱维度）的诊断与建议")
    question_advice: list[QuestionAdvice] = Field(default_factory=list, description="针对重点/薄弱面试题的逐题优化建议")
    action_plan: list[ActionPlanItem] = Field(default_factory=list, description="3-5 条短期 1-2 周内可执行的练习提升计划")
    closing_encouragement: str = Field(default="", description="简短鼓励与下一次模拟练习提示，不得作为录用结论")


class CandidateAdvice(FlexibleModel):
    """落盘与返回给前端的面试后候选人建议结果（含可用性与降级信息）。"""
    available: bool = True
    model: str = ""
    latency_ms: Optional[Union[int, float]] = None
    error: str = ""
    overall_summary: str = ""
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    pacing_feedback: str = ""
    dimension_advice: list[DimensionAdvice] = Field(default_factory=list)
    question_advice: list[QuestionAdvice] = Field(default_factory=list)
    action_plan: list[ActionPlanItem] = Field(default_factory=list)
    closing_encouragement: str = ""


class InterviewEvaluationReport(FlexibleModel):
    overall_score: Optional[Union[int, float]] = None
    model_overall_score: Optional[Union[int, float]] = None
    dimension_scores: list[InterviewDimensionScore] = Field(default_factory=list)
    question_results: list[InterviewQuestionResult] = Field(default_factory=list)
    live_scores: list[LiveScoreSnapshot] = Field(default_factory=list)
    advice: Optional[CandidateAdvice] = None
    jev: Optional[JEVResult] = None


class ArchivedEvaluationRecord(FlexibleModel):
    ts: Optional[str] = None
    answer: Optional[str] = None
    evaluation: dict[str, Any] = Field(default_factory=dict)
