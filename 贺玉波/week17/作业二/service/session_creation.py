"""Creation of realtime voice interview sessions."""
from agent.realtime_interviewer_prompt import build_instructions
from models import ArchivedSessionConfig, CreateVoiceSessionRequest, CreateVoiceSessionResponse, DuplexSessionConfig

from config import env_api_key
from storage.archive import SessionArchive, new_session_id
from .session import STATE


def create_voice_session(request: CreateVoiceSessionRequest) -> CreateVoiceSessionResponse:
    api_key = request.api_key.strip() or env_api_key()
    if not api_key:
        raise ValueError("api_key is required (页面填写或 .env 配置 DOUBAO_API_KEY)")

    archive_id = request.archive_id.strip()
    if archive_id:
        archive = SessionArchive(archive_id)
        if not archive.exists():
            raise ValueError("面试准备档案不存在，请重新准备面试")
        metadata = archive.read_json("metadata.json", {}) or {}
        if metadata.get("status") != "prepared":
            raise ValueError("该面试方案已经开始过，请重新准备后再开始")
    else:
        archive_id = new_session_id()
        archive = SessionArchive.create(archive_id, {"status": "starting"})

    topic = request.topic.strip() or request.job_description.strip()
    question_payloads = [
        item.model_dump(mode="json", exclude_unset=True) if hasattr(item, "model_dump") else item
        for item in request.questions
    ]
    questions = [
        item for item in question_payloads
        if (item.get("question") if isinstance(item, dict) else item)
    ]
    instructions = build_instructions(
        topic,
        questions,
        request.agent_role.strip(),
        request.opening.strip(),
        request.closing.strip(),
        candidate_resume=request.resume,
    )
    # 用户填写的密钥只传给当前内存会话；归档配置仅保存不含密钥的会话参数。
    config_data = request.model_dump(mode="python", exclude={"api_key"})
    config_data.update(api_key=api_key, archive_id=archive_id, topic=topic, questions=questions, instructions=instructions)
    session_config = DuplexSessionConfig.model_validate(config_data)

    archive.write_text("job_description.txt", topic)
    if request.resume.strip() or not archive.read_text("resume.txt").strip():
        archive.write_text("resume.txt", request.resume)
    archive.write_text("evaluation_criteria.txt", request.evaluation_criteria)
    archive.write_json("session_config.json", ArchivedSessionConfig(
        title=request.title or "模拟面试",
        questions=questions,
        evaluation_criteria=request.evaluation_criteria,
    ))
    archive.update_metadata(status="starting", title=request.title or "模拟面试", question_count=len(questions))
    session = STATE.create(session_config)
    return CreateVoiceSessionResponse(session_id=session.id, has_env_key=bool(env_api_key()))
