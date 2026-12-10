"""Shared request dependencies for FastAPI routers."""
from fastapi import HTTPException

from service.session import STATE
from storage.archive import SessionArchive


def active_session(session_id: str):
    session = STATE.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="session not found")
    return session


def archive_or_404(session_id: str, message: str = "interview not found"):
    try:
        archive = SessionArchive(session_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=message) from exc
    if not archive.exists():
        raise HTTPException(status_code=404, detail=message)
    return archive
