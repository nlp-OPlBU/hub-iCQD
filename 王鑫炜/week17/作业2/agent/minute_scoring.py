"""用 Jev 评价截至当前时间点的候选人回答。"""

from config import JEV_MODEL, JEV_URL, MINUTE_SCORE_INTERVAL_SECONDS, jev_api_key
from models import JEVInterviewState, JEVQuestionDefinition
from models.report import InterviewMinuteScore
from .base.jev_client import JEVClient
from .post_interview_scoring import normalize_scores


ANSWER_QUALITY = JEVQuestionDefinition(
    type="score",
    instructions=(
        "根据岗位要求，评价转写中候选人已经给出的回答。"
        "考虑相关性、事实正确性和具体依据。面试官的发言只用来理解题目。"
        "不推断未回答问题的表现，也不考虑岗位无关的个人属性。"
    ),
    criteria=[
        "回答偏题或存在关键事实错误。",
        "回答与问题有少量关联，但缺少核心内容。",
        "回答核心方向正确，但缺少关键细节或依据。",
        "回答正确且具体，解释了主要方法和理由。",
        "回答准确完整，能用实例、结果或权衡佐证。",
    ],
)


def score_snapshot(config, transcript, elapsed_seconds):
    api_key = jev_api_key()
    if not api_key:
        return InterviewMinuteScore(elapsed_seconds=elapsed_seconds, status="unavailable")
    client = JEVClient(
        url=JEV_URL,
        model=JEV_MODEL,
        timeout=min(12, MINUTE_SCORE_INTERVAL_SECONDS * 0.8),
    )
    payload, error = client.request(
        state=JEVInterviewState(
            job_description=config.topic,
            evaluation_criteria=config.evaluation_criteria,
            transcript=transcript,
        ),
        questions={"answer_quality": ANSWER_QUALITY},
        api_key=api_key,
    )
    if not error and payload is not None:
        score = normalize_scores(payload.answers).get("answer_quality")
        if score is not None:
            return InterviewMinuteScore(elapsed_seconds=elapsed_seconds, status="scored", score=score.score)
    return InterviewMinuteScore(elapsed_seconds=elapsed_seconds, status="unavailable")
