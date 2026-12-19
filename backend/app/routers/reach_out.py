from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.ratelimit import limiter
from app.core.timeutil import iso
from app.db import get_db
from app.deps import get_current_user
from app.models import ConnectionAction, User
from app.services import reach_out as svc
from app.services.gemini import GeminiError, GeminiService, get_chat_gemini_service
from app.services.safety import safety_payload, screen

router = APIRouter(prefix="/api/reach-out", tags=["reach-out"])


class DraftIn(BaseModel):
    person: str | None = Field(None, max_length=100)
    relationship: str | None = Field(None, max_length=60)
    situation: str | None = Field(None, max_length=1000)
    tone: Literal["gentle", "direct", "light"] = "gentle"
    language: str | None = Field(None, max_length=30)


class ActionIn(BaseModel):
    kind: Literal["message", "ladder", "reconnect"]
    step: int | None = Field(None, ge=1, le=5)
    person: str | None = Field(None, max_length=100)


@router.get("")
def get_summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return svc.summary(db, user)


@router.post("/draft")
def draft(body: DraftIn, user: User = Depends(get_current_user),
          gemini: GeminiService = Depends(get_chat_gemini_service)):
    """Message drafts the person edits and sends themselves. EMORA never sends them."""
    limiter.check(f"reach-draft:{user.id}", limit=20, window_seconds=600)
    person = (body.person or "").strip() or None
    situation = (body.situation or "").strip() or None
    flag = screen(situation or "")
    language = body.language or {"te": "Telugu", "hi": "Hindi"}.get(user.language or "")
    source, model = "ai_generated", None
    try:
        if not gemini.configured:
            raise GeminiError("not_configured", "not configured")
        result, model = gemini.generate_json(system=svc.SYSTEM, schema=svc.DraftSet, temperature=0.9,
                                             prompt=svc.draft_prompt(person, body.relationship, situation, body.tone,
                                                                     language), return_model=True)
        drafts = [d.strip() for d in result.drafts if d and d.strip()][:3]
        if not drafts:
            raise GeminiError("invalid_output", "empty")
    except GeminiError:
        drafts, source = svc.template_drafts(person, situation), "template"
    return {"drafts": drafts, "source": source, "model": model, "safety": safety_payload(flag)}


@router.post("/actions", status_code=201)
def record_action(body: ActionIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.services import gamification

    a = ConnectionAction(user_id=user.id, kind=body.kind, step=body.step if body.kind == "ladder" else None,
                         person=(body.person or "").strip() or None)
    db.add(a)
    db.commit()
    xp = gamification.award_event(db, user, "reach_out", a.id)
    db.commit()
    return {"id": a.id, "kind": a.kind, "step": a.step, "person": a.person, "created_at": iso(a.created_at),
            "xp": xp, "summary": svc.summary(db, user)}
