"""Speech-to-text for voice input in the companion chat (transcript only)."""

import os
import tempfile

from fastapi import APIRouter, Depends, File, UploadFile

from app.core.errors import APIError
from app.core.ratelimit import limiter
from app.deps import get_current_user
from app.models import User
from app.services.transcription import Transcriber, get_transcriber

router = APIRouter(prefix="/api/speech", tags=["speech"])
MAX_AUDIO_BYTES = 10 * 1024 * 1024


@router.post("/transcribe")
def transcribe(audio: UploadFile = File(...), user: User = Depends(get_current_user),
               transcriber: Transcriber = Depends(get_transcriber)):
    limiter.check(f"stt:{user.id}", limit=30, window_seconds=600)
    if not transcriber.available:
        raise APIError(503, "transcription_unavailable", transcriber.unavailable_reason or "Transcription unavailable.")
    data = audio.file.read(MAX_AUDIO_BYTES + 1)
    if len(data) > MAX_AUDIO_BYTES:
        raise APIError(413, "audio_too_large", "Recording is too large (max 10 MB).")
    if len(data) < 1000:
        raise APIError(422, "audio_too_short", "Recording is empty or too short.")
    suffix = ".wav" if (audio.filename or "").endswith(".wav") else ".webm"
    fd, path = tempfile.mkstemp(suffix=suffix)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        r = transcriber.transcribe(path)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
    if r.status == "error":
        raise APIError(502, "transcription_failed", r.message or "Transcription failed.")
    return {"status": r.status, "text": r.text, "language": r.language, "message": r.message}
