"""Interview plan preparation and input archiving."""
import base64
import binascii
from pathlib import Path

from agent.base.llm_client import LLMClient
from agent.interview_preparation import InterviewQuestionAgent
from models import InterviewPreparationRequest, PrepareInterviewRequest, PrepareInterviewResponse

from config import openai_env
from storage.archive import SessionArchive, new_session_id
from utils.time import now_iso

MAX_JOB_IMAGE_BYTES = 8 * 1024 * 1024
MAX_JOB_IMAGES_TOTAL_BYTES = 10 * 1024 * 1024
MAX_RESUME_BYTES = 8 * 1024 * 1024
MAX_RESUME_IMAGE_BYTES = 8 * 1024 * 1024
MAX_RESUME_IMAGES_TOTAL_BYTES = 10 * 1024 * 1024
DIFFICULTY_LABELS = {"easy": "基础", "medium": "中等", "hard": "进阶"}
IMAGE_EXTENSIONS = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}


def _decode_base64(value: str, label: str) -> bytes:
    try:
        return base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError(f"{label}内容无效") from exc


def prepare_interview(request: PrepareInterviewRequest) -> PrepareInterviewResponse:
    """Validate uploaded bytes, persist source material, and generate a typed plan."""
    screenshots = []
    screenshot_bytes = []
    total_image_bytes = 0
    for image in request.job_screenshots:
        # 按解码后的真实字节数限额，避免 Base64 字符串长度与文件大小不一致。
        content = _decode_base64(image.content_base64, "岗位截图")
        if not content or len(content) > MAX_JOB_IMAGE_BYTES:
            raise ValueError("每张岗位截图不能超过 8 MB")
        total_image_bytes += len(content)
        if total_image_bytes > MAX_JOB_IMAGES_TOTAL_BYTES:
            raise ValueError("岗位截图合计不能超过 10 MB")
        screenshot_bytes.append(content)
        screenshots.append({"mime_type": image.mime_type, "content_base64": image.content_base64})

    resume_file = None
    resume_extension = ""
    if request.resume_document:
        resume_file = _decode_base64(request.resume_document.content_base64, "简历文件")
        if not resume_file or len(resume_file) > MAX_RESUME_BYTES:
            raise ValueError("简历文件不能超过 8 MB")
        resume_extension = Path(request.resume_document.filename).suffix.lower()

    resume_image_bytes = []
    total_resume_image_bytes = 0
    for image in request.resume_images:
        content = _decode_base64(image.content_base64, "简历图片")
        if not content or len(content) > MAX_RESUME_IMAGE_BYTES:
            raise ValueError("每张简历图片不能超过 8 MB")
        total_resume_image_bytes += len(content)
        if total_resume_image_bytes > MAX_RESUME_IMAGES_TOTAL_BYTES:
            raise ValueError("简历图片合计不能超过 10 MB")
        resume_image_bytes.append(content)

    title = request.title.strip() or "模拟面试"
    archive = SessionArchive.create(new_session_id(), {
        "status": "preparing",
        "title": title,
        "technical_question_count": request.technical_question_count,
        "nontechnical_question_count": request.nontechnical_question_count,
        "difficulty": request.difficulty,
    })
    archive.write_text("job_description.txt", request.job_description.strip())
    resume_text = request.resume.strip()
    if not resume_text and request.resume_images:
        resume_text = "（候选人简历以图片形式提供；原始图片保存在本次面试归档中。）"
    archive.write_text("resume.txt", resume_text)
    if resume_file:
        archive.write_bytes("resume_original" + resume_extension, resume_file)
    resume_image_files = []
    for index, (image, content) in enumerate(zip(request.resume_images, resume_image_bytes), 1):
        filename = f"resume_image_{index:02d}{IMAGE_EXTENSIONS[image.mime_type]}"
        resume_image_files.append(filename)
        archive.write_bytes(filename, content)
    screenshot_files = []
    for index, (image, content) in enumerate(zip(request.job_screenshots, screenshot_bytes), 1):
        filename = f"job_screenshot_{index:02d}{IMAGE_EXTENSIONS[image.mime_type]}"
        screenshot_files.append(filename)
        archive.write_bytes(filename, content)
    if request.resume_document:
        resume_source = request.resume_document.filename
    elif resume_image_files:
        resume_source = ", ".join(
            image.filename or archived_name
            for image, archived_name in zip(request.resume_images, resume_image_files)
        )
    else:
        resume_source = "pasted text"
    archive.write_json("preparation_request.json", InterviewPreparationRequest(
        job_title=request.title,
        technical_question_count=request.technical_question_count,
        nontechnical_question_count=request.nontechnical_question_count,
        difficulty=request.difficulty,
        resume_source=resume_source,
        resume_images=resume_image_files,
        job_screenshots=screenshot_files,
    ))

    api_key, base_url, model = openai_env()
    try:
        question_agent = InterviewQuestionAgent(
            llm_client=LLMClient(model=model, api_key=api_key, base_url=base_url),
        )
        plan = question_agent.generate_plan(
            job_description=request.job_description.strip(),
            resume=request.resume.strip(),
            technical_question_count=request.technical_question_count,
            nontechnical_question_count=request.nontechnical_question_count,
            difficulty=DIFFICULTY_LABELS[request.difficulty],
            resume_images=[
                {"mime_type": image.mime_type, "content_base64": image.content_base64}
                for image in request.resume_images
            ],
            job_screenshots=screenshots,
        )
        archive.write_json("plan.json", plan)
        extracted_job = str(plan.extracted_job_description or "").strip()
        raw_job = request.job_description.strip()
        if raw_job and extracted_job and extracted_job not in raw_job:
            effective_job = f"{raw_job}\n\n【岗位截图识别内容】\n{extracted_job}"
        else:
            effective_job = raw_job or extracted_job or str(plan.role_summary or "").strip()
        if effective_job:
            archive.write_text("job_description.txt", effective_job)

        extracted_resume = str(plan.extracted_resume or "").strip()
        raw_resume = request.resume.strip()
        if raw_resume and extracted_resume and extracted_resume not in raw_resume:
            effective_resume = f"{raw_resume}\n\n【简历图片识别内容】\n{extracted_resume}"
        else:
            effective_resume = raw_resume or extracted_resume
        if effective_resume:
            archive.write_text("resume.txt", effective_resume)

        archive.write_text("evaluation_criteria.txt", "\n".join(plan.evaluation_criteria))
        if plan.role_summary:
            archive.write_text("role_summary.txt", plan.role_summary)
        archive.update_metadata(
            status="prepared",
            title=plan.role_title or title,
            role_summary=plan.role_summary,
            question_count=len(plan.questions),
            prepared_at=now_iso(),
        )
    except Exception as exc:
        archive.update_metadata(status="preparation_failed", last_error=str(exc))
        raise
    return PrepareInterviewResponse(preparation_id=archive.id, plan=plan)
