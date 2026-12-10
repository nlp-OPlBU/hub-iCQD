"""接口层 - 对话路由：只负责参数校验、调用服务、转换错误。"""

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import get_chat_service
from app.clients.jev_client import JevClientError
from app.schemas.chat import ChatRequest, ChatResponse, ResetRequest
from app.services.chat_service import ChatService


router = APIRouter(prefix="/api", tags=["chat"])


@router.post("/chat", response_model=ChatResponse)
def chat(
    payload: ChatRequest,
    service: ChatService = Depends(get_chat_service),
) -> ChatResponse:
    """接收用户提问，返回机器人回复及 Jev 分类结果。"""
    try:
        reply = service.chat(payload.session_id, payload.message)
    except JevClientError as error:
        # Jev 服务异常：返回 502，前端可展示友好提示。
        raise HTTPException(status_code=502, detail=str(error)) from error
    except Exception as error:  # noqa: BLE001 - 兜底为 500，避免泄漏堆栈
        raise HTTPException(
            status_code=500,
            detail=f"生成回复失败：{error}",
        ) from error

    return ChatResponse(
        session_id=payload.session_id,
        answer=reply.answer,
        is_shopping=reply.is_shopping,
        shopping_probability=reply.shopping_probability,
        category=reply.category,
        category_label=reply.category_label,
        category_confidence=reply.category_confidence,
    )


@router.post("/chat/reset")
def reset_chat(
    payload: ResetRequest,
    service: ChatService = Depends(get_chat_service),
) -> dict:
    """清空指定会话的多轮上下文。"""
    service.reset(payload.session_id)
    return {"ok": True}
