from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import get_db
from app.services.email import EmailProvider, get_email_provider
from app.services.gemini import GeminiService, get_gemini_service
from app.services.model_registry import stress_slot, voice_slot

router = APIRouter(tags=["health"])


@router.get("/health")
def health(db: Session = Depends(get_db), gemini: GeminiService = Depends(get_gemini_service),
           email: EmailProvider = Depends(get_email_provider)):
    """Dependency status without secrets. Heavy ML models are reported as configured, not force-loaded."""
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:  # noqa: BLE001
        db_ok = False
    from app.services.face_model import _face_model  # noqa: PLC2701 - status only, do not trigger loading
    from app.services.transcription import _transcriber

    def lazy(obj, attr="available"):
        if obj is None or not getattr(obj, "_load_attempted", getattr(obj, "_attempted", False)):
            return "not_loaded_yet"
        return "ready" if getattr(obj, attr) else "unavailable"

    body = {
        "status": "ok" if db_ok else "degraded",
        "database": "ok" if db_ok else "unavailable",
        "gemini": "configured" if gemini.configured else "not_configured",
        "email_provider": email.name,
        "email_configured": email.configured,
        "face_model": lazy(_face_model),
        "transcription": lazy(_transcriber),
        "voice_emotion_model": "ready" if voice_slot.status().available else "not_available",
        "stress_evaluator_v2": "ready" if stress_slot.status().available else "not_available",
    }
    return JSONResponse(status_code=200 if db_ok else 503, content=body)
