"""FastAPI routes for realtime voice sessions and their SSE event stream."""
import hmac
import json
import queue
import time

from fastapi import APIRouter, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from agent.interview_coach_prompt import (
    COACHING_SILENCE_GOODBYE_TEXT,
    COACHING_SILENCE_NUDGE_TEXT,
    COACHING_TIMEOUT_GOODBYE_TEXT,
)
from agent.realtime_interviewer_prompt import SILENCE_GOODBYE_TEXT, SILENCE_NUDGE_TEXT, TIMEOUT_GOODBYE_TEXT
from config import access_sign
from models import (
    APIResponse,
    AudioRequest,
    CloseSessionRequest,
    CreateVoiceSessionRequest,
    CreateVoiceSessionResponse,
    MuteRequest,
    PromptRequest,
    PromptResponse,
    SessionRequest,
    TextRequest,
)
from service.session import STATE
from service.session_creation import create_voice_session

from .dependencies import active_session


router = APIRouter()
PROMPT_TEXTS = {
    "nudge": SILENCE_NUDGE_TEXT,
    "goodbye": SILENCE_GOODBYE_TEXT,
    "timeout": TIMEOUT_GOODBYE_TEXT,
}
COACHING_PROMPT_TEXTS = {
    "nudge": COACHING_SILENCE_NUDGE_TEXT,
    "goodbye": COACHING_SILENCE_GOODBYE_TEXT,
    "timeout": COACHING_TIMEOUT_GOODBYE_TEXT,
}
AUDIO_FRAME_BYTES = 640


@router.post("/session", response_model=CreateVoiceSessionResponse)
def create_session(payload: CreateVoiceSessionRequest):
    return create_voice_session(payload)


@router.post("/audio", response_model=APIResponse)
def send_audio(payload: AudioRequest):
    active_session(payload.session_id).send_audio(payload.audio)
    return APIResponse()


@router.websocket("/audio/ws")
async def audio_uplink(websocket: WebSocket, session_id: str = Query(min_length=1)):
    """Receive ordered binary PCM frames and control messages for one live session."""
    required = access_sign()
    if required:
        provided = (websocket.cookies.get("_sign") or websocket.query_params.get("sign") or "").strip()
        if not provided or not hmac.compare_digest(provided, required):
            await websocket.close(code=4403, reason="invalid or missing sign")
            return

    await websocket.accept()
    session = STATE.get(session_id)
    if session is None or session.closed.is_set():
        await websocket.close(code=4404, reason="session not found")
        return

    try:
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                break

            audio_frame = message.get("bytes")
            if audio_frame is not None:
                if len(audio_frame) != AUDIO_FRAME_BYTES:
                    await websocket.send_json({
                        "type": "error",
                        "message": f"PCM frame must be {AUDIO_FRAME_BYTES} bytes",
                    })
                    await websocket.close(code=1003, reason="invalid PCM frame size")
                    break
                await run_in_threadpool(session.send_audio_bytes, audio_frame)
                continue

            raw_command = message.get("text")
            if raw_command is None:
                continue
            command = {}
            try:
                command = json.loads(raw_command)
                command_type = command.get("type")
                if command_type == "flush":
                    pass
                elif command_type == "audio_commit":
                    await run_in_threadpool(session.commit_audio)
                elif command_type == "mute":
                    muted = command.get("muted")
                    if not isinstance(muted, bool):
                        raise ValueError("mute command requires a boolean muted value")
                    await run_in_threadpool(session.set_muted, muted)
                else:
                    raise ValueError("unsupported audio WebSocket command")
                await websocket.send_json({
                    "type": "ack",
                    "request_id": str(command.get("request_id") or ""),
                })
            except (json.JSONDecodeError, AttributeError, TypeError, ValueError) as exc:
                await websocket.send_json({
                    "type": "error",
                    "request_id": str(command.get("request_id") or "") if isinstance(command, dict) else "",
                    "message": str(exc) or "invalid audio WebSocket command",
                })
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        try:
            await websocket.send_json({"type": "error", "message": str(exc) or "audio forwarding failed"})
            await websocket.close(code=1011, reason="audio forwarding failed")
        except (RuntimeError, WebSocketDisconnect):
            pass
    finally:
        if not session.closed.is_set():
            await run_in_threadpool(session.close, "audio_ws_disconnect")


@router.post("/audio_commit", response_model=APIResponse)
def commit_audio(payload: SessionRequest):
    active_session(payload.session_id).commit_audio()
    return APIResponse()


@router.post("/mute", response_model=APIResponse)
def mute(payload: MuteRequest):
    active_session(payload.session_id).set_muted(payload.muted)
    return APIResponse()


@router.post("/text", response_model=APIResponse)
def send_text(payload: TextRequest):
    text = payload.text.strip()
    if not text:
        raise ValueError("text is required")
    active_session(payload.session_id).send_text(text)
    return APIResponse()


@router.post("/prompt", response_model=PromptResponse)
def prompt(payload: PromptRequest):
    session = active_session(payload.session_id)
    texts = COACHING_PROMPT_TEXTS if session.config.session_mode == "coaching" else PROMPT_TEXTS
    text = texts[payload.kind]
    session.speak(text)
    return PromptResponse(text=text)


@router.post("/close", response_model=APIResponse)
def close_session(payload: CloseSessionRequest):
    STATE.close(payload.session_id, payload.reason)
    return APIResponse()


@router.get("/events")
def events(session_id: str = Query(min_length=1)):
    session = STATE.get_for_events(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="session not found")

    def event_stream():
        terminal_sent = False
        try:
            while True:
                try:
                    event = session.events.get(timeout=5)
                except queue.Empty:
                    event = {"type": "local.ping", "ts": time.time()}
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
                if event.get("type") == "local.closed":
                    terminal_sent = True
                    STATE.release(session.id, session)
                    return
        finally:
            if not terminal_sent and not session.closed.is_set():
                session.close("sse_disconnect")

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
