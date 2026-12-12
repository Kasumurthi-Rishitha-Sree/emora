"""Face Analysis Lab pages (demo only, FACE_LAB=true, reachable only from this computer)."""

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, HTMLResponse

from app.core.errors import APIError
from app.services import face_lab

router = APIRouter(prefix="/face-lab", tags=["face-lab"], include_in_schema=False)
PAGE = Path(__file__).resolve().parents[1] / "static" / "face_lab.html"
LOCAL = {"127.0.0.1", "::1", "localhost", "testclient"}


def _guard(request: Request) -> None:
    if not face_lab.enabled():
        raise APIError(404, "not_found", "Not Found")
    host = request.client.host if request.client else ""
    if host not in LOCAL:
        raise APIError(403, "local_only", "The Face Analysis Lab only opens on the computer running EMORA.")


@router.get("", response_class=HTMLResponse)
def page(request: Request):
    _guard(request)
    return HTMLResponse(PAGE.read_text(encoding="utf-8"))


@router.get("/api/sessions")
def sessions(request: Request):
    _guard(request)
    return {"items": face_lab.saved_sessions()}


@router.get("/api/sessions/{sid}")
def session(sid: str, request: Request):
    _guard(request)
    d = face_lab.session_detail(sid)
    if not d:
        raise APIError(404, "not_found", "No Face Lab record for this session.")
    return d


@router.get("/api/frames/{sid}/{name}")
def frame(sid: str, name: str, request: Request):
    _guard(request)
    p = face_lab.thumbnail_path(sid, name)
    if not p:
        raise APIError(404, "not_found", "Frame not found.")
    return FileResponse(p, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.delete("/api/data")
def delete_all(request: Request):
    _guard(request)
    return {"deleted_sessions": face_lab.delete_all()}
