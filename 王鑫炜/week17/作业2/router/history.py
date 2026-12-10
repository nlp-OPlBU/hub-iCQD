"""FastAPI routes for browsing local interview archives."""
import mimetypes
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from storage.archive import list_archives

from .dependencies import archive_or_404


router = APIRouter()


@router.get("/history")
def history_list():
    return {"ok": True, "items": list_archives()}


@router.get("/history/{session_id}/file")
def history_file(session_id: str, name: str = Query(default="")):
    archive = archive_or_404(session_id, "file not found")
    try:
        content = archive.read_file(name)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail="file not found") from exc
    content_type = mimetypes.guess_type(name)[0] or "application/octet-stream"
    return Response(
        content=content,
        media_type=content_type,
        headers={"Content-Disposition": "attachment; filename*=UTF-8''" + quote(name)},
    )


@router.get("/history/{session_id}")
def history_detail(session_id: str):
    archive = archive_or_404(session_id)
    return {"ok": True, **archive.detail()}
