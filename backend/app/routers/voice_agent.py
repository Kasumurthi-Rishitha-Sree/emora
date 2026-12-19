from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.errors import APIError
from app.core.ratelimit import limiter
from app.db import get_db
from app.deps import get_current_user
from app.models import ChatMessage, Conversation, User, utcnow
from app.services import voice_agent as svc
from app.services import wellbeing
from app.services.safety import safety_payload, screen

router = APIRouter(prefix="/api/voice-agent", tags=["voice-agent"])

AGENT_MODEL = "elevenlabs-agent"


class TurnIn(BaseModel):
    conversation_id: str | None = None
    role: Literal["user", "agent"]
    text: str = Field(min_length=1, max_length=4000)


@router.get("/status")
def status(user: User = Depends(get_current_user)):
    return {"available": svc.configured(), "provider": "elevenlabs"}


@router.post("/session")
def start_session(user: User = Depends(get_current_user)):
    """A short-lived signed URL for one voice call. The ElevenLabs key never reaches the browser."""
    limiter.check(f"voice-agent:{user.id}", limit=10, window_seconds=600)
    try:
        url = svc.signed_url()
    except svc.VoiceAgentError as exc:
        code = str(exc)
        if code == "not_configured":
            raise APIError(503, "voice_agent_not_configured", "The natural voice is not set up on this server.")
        raise APIError(502, "voice_agent_unavailable",
                       "The natural voice is not reachable right now. The built-in voice still works.") from exc
    return {"signed_url": url, **svc.session_config(user.display_name, user.language or "en")}


@router.post("/turn")
def record_turn(body: TurnIn, background: BackgroundTasks, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    """Saves one spoken sentence of the call. The person's sentences go through the crisis screen."""
    limiter.check(f"voice-turn:{user.id}", limit=120, window_seconds=600)
    conv = db.get(Conversation, body.conversation_id) if body.conversation_id else None
    if conv is None or conv.user_id != user.id:
        conv = Conversation(user_id=user.id, title="Voice call")
        db.add(conv)
        db.flush()
    text = body.text.strip()
    flag = screen(text) if body.role == "user" else None
    db.add(ChatMessage(conversation_id=conv.id, user_id=user.id, role="user" if body.role == "user" else "assistant",
                       content=text, safety_flag=flag, model=None if body.role == "user" else AGENT_MODEL))
    conv.updated_at = utcnow()
    db.commit()
    alert = None
    if flag:
        a = wellbeing.maybe_crisis_auto(db, user, flag, "voice_agent")
        if a:
            background.add_task(wellbeing.deliver, a.id)
            alert = wellbeing.alert_out(a)
    return {"conversation_id": conv.id, "safety": safety_payload(flag), "crisis_alert": alert}
