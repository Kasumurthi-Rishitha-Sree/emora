from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import APIError, not_found
from app.core.ratelimit import limiter
from app.core.security import sha256_hex
from app.core.timeutil import iso
from app.db import get_db
from app.deps import get_current_user
from app.services import gamification
from app.models import EmotionCorrection, JournalAnalysis, JournalEntry, User, utcnow
from app.services.emotion_analysis import EMOTION_VOCABULARY, PROMPT_VERSION, analyze_entry, normalize_emotion
from app.services.gemini import GeminiError, GeminiService, gemini_http_error, get_gemini_service
from app.services.safety import safety_payload, screen

router = APIRouter(prefix="/api/journal", tags=["journal"])

MAX_CONTENT = 20000


class EntryCreate(BaseModel):
    title: str = Field("", max_length=200)
    content: str = Field("", max_length=MAX_CONTENT)
    status: Literal["draft", "saved"] = "draft"


class EntryUpdate(EntryCreate):
    base_version: int = Field(ge=1)


class FeedbackIn(BaseModel):
    verdict: Literal["confirmed", "corrected", "inaccurate"]
    primary_emotion: str | None = None
    secondary_emotions: list[str] | None = None
    note: str | None = Field(None, max_length=500)


def _content_hash(e: JournalEntry, model: str) -> str:
    return sha256_hex(f"{PROMPT_VERSION}|{model}|{e.title}|{e.content}")


def _correction_out(c: EmotionCorrection) -> dict:
    return {"id": c.id, "verdict": c.verdict, "primary_emotion": c.primary_emotion,
            "secondary_emotions": c.secondary_emotions or [], "note": c.note, "created_at": iso(c.created_at)}


def _analysis_out(a: JournalAnalysis) -> dict:
    return {
        "id": a.id, "status": a.status, "model": a.model, "prompt_version": a.prompt_version,
        "result": a.result, "error_code": a.error_code, "created_at": iso(a.created_at),
        "corrections": [_correction_out(c) for c in a.corrections],
        "latest_correction": _correction_out(a.corrections[-1]) if a.corrections else None,
        "source": "ai_interpretation",
    }


def effective_emotions(a: JournalAnalysis | None) -> dict | None:
    """User correction wins over the AI prediction (the prediction itself is kept)."""
    if not a or a.status != "completed" or not a.result:
        return None
    corr = a.corrections[-1] if a.corrections else None
    if corr and corr.verdict == "corrected" and corr.primary_emotion:
        return {"primary": corr.primary_emotion, "secondary": corr.secondary_emotions or [], "source": "user_corrected"}
    if corr and corr.verdict == "inaccurate":
        return None
    return {"primary": a.result.get("primary_emotion"), "secondary": a.result.get("secondary_emotions", []),
            "source": "user_confirmed" if corr and corr.verdict == "confirmed" else "ai"}


def _latest_completed(e: JournalEntry) -> JournalAnalysis | None:
    done = [a for a in e.analyses if a.status == "completed"]
    return done[-1] if done else None


def _entry_out(e: JournalEntry, gemini_model: str, full: bool = True) -> dict:
    latest = e.analyses[-1] if e.analyses else None
    completed = _latest_completed(e)
    if not latest:
        analysis_status = "not_analyzed"
    elif latest.status == "failed":
        analysis_status = "failed"
    elif completed and completed.content_hash != _content_hash(e, completed.model):
        analysis_status = "outdated"
    else:
        analysis_status = "analyzed"
    out = {
        "id": e.id, "title": e.title, "status": e.status, "version": e.version,
        "created_at": iso(e.created_at), "updated_at": iso(e.updated_at),
        "analysis_status": analysis_status,
        "emotions": effective_emotions(completed),
        "word_count": len(e.content.split()),
    }
    if full:
        out["content"] = e.content
        out["analyses"] = [_analysis_out(a) for a in e.analyses]
    else:
        out["preview"] = e.content[:160]
    return out


def _get_entry(db: Session, user: User, entry_id: str) -> JournalEntry:
    e = db.get(JournalEntry, entry_id)
    if not e or e.user_id != user.id:
        raise not_found("Journal entry")
    return e


@router.get("/emotions")
def emotion_vocabulary():
    return {"emotions": EMOTION_VOCABULARY}


@router.post("", status_code=201)
def create_entry(body: EntryCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db),
                 gemini: GeminiService = Depends(get_gemini_service)):
    if body.status == "saved" and not body.content.strip():
        raise APIError(422, "empty_entry", "Write something before saving the entry.")
    e = JournalEntry(user_id=user.id, title=body.title.strip(), content=body.content, status=body.status)
    db.add(e)
    db.flush()
    if e.status == "saved":
        gamification.award_event(db, user, "journal", e.id)
    db.commit()
    return _entry_out(e, gemini.model)


@router.get("")
def list_entries(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
                 status: Literal["draft", "saved"] | None = None,
                 user: User = Depends(get_current_user), db: Session = Depends(get_db),
                 gemini: GeminiService = Depends(get_gemini_service)):
    q = select(JournalEntry).where(JournalEntry.user_id == user.id)
    if status:
        q = q.where(JournalEntry.status == status)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(JournalEntry.updated_at.desc()).limit(limit).offset(offset)).all()
    return {"items": [_entry_out(e, gemini.model, full=False) for e in rows], "total": total,
            "limit": limit, "offset": offset}


@router.get("/{entry_id}")
def get_entry(entry_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db),
              gemini: GeminiService = Depends(get_gemini_service)):
    return _entry_out(_get_entry(db, user, entry_id), gemini.model)


@router.put("/{entry_id}")
def update_entry(entry_id: str, body: EntryUpdate, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db), gemini: GeminiService = Depends(get_gemini_service)):
    e = _get_entry(db, user, entry_id)
    if body.base_version != e.version:
        raise APIError(409, "version_conflict",
                       "This entry was changed elsewhere (another tab or device). Reload to see the latest version.",
                       {"current_version": e.version})
    if body.status == "saved" and not body.content.strip():
        raise APIError(422, "empty_entry", "Write something before saving the entry.")
    changed = (e.title, e.content, e.status) != (body.title.strip(), body.content, body.status)
    if changed:
        e.title, e.content, e.status = body.title.strip(), body.content, body.status
        e.version += 1
        e.updated_at = utcnow()
        if e.status == "saved":
            gamification.award_event(db, user, "journal", e.id)  # once per entry
        db.commit()
    return _entry_out(e, gemini.model)


@router.delete("/{entry_id}", status_code=204)
def delete_entry(entry_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_get_entry(db, user, entry_id))
    db.commit()


@router.post("/{entry_id}/analyze")
def analyze(entry_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db),
            gemini: GeminiService = Depends(get_gemini_service)):
    e = _get_entry(db, user, entry_id)
    if len(e.content.strip()) < 3:
        raise APIError(422, "empty_entry", "The entry is empty. Write something before asking for a reflection.")
    safety = safety_payload(screen(e.content))
    h = _content_hash(e, gemini.model)
    cached = next((a for a in reversed(e.analyses) if a.status == "completed" and a.content_hash == h), None)
    if cached:  # never pay twice for the same analysis
        return {"analysis": _analysis_out(cached), "cached": True, "safety": safety}

    limiter.check(f"analyze:{user.id}", limit=30, window_seconds=3600)
    try:
        result, used_model = analyze_entry(gemini, e.title, e.content)
    except GeminiError as exc:
        db.add(JournalAnalysis(entry_id=e.id, user_id=user.id, status="failed", content_hash=h, model=gemini.model,
                               prompt_version=PROMPT_VERSION, result=None, error_code=exc.code))
        db.commit()
        err = gemini_http_error(exc)
        err.details = {"safety": safety} if safety else None
        raise err
    a = JournalAnalysis(entry_id=e.id, user_id=user.id, status="completed", content_hash=h, model=used_model,
                        prompt_version=PROMPT_VERSION, result=result.model_dump())
    db.add(a)
    db.commit()
    db.refresh(a)
    return {"analysis": _analysis_out(a), "cached": False, "safety": safety}


@router.post("/{entry_id}/analyses/{analysis_id}/feedback", status_code=201)
def feedback(entry_id: str, analysis_id: str, body: FeedbackIn, user: User = Depends(get_current_user),
             db: Session = Depends(get_db)):
    e = _get_entry(db, user, entry_id)
    a = db.get(JournalAnalysis, analysis_id)
    if not a or a.entry_id != e.id or a.user_id != user.id:
        raise not_found("Analysis")
    if a.status != "completed":
        raise APIError(409, "analysis_failed", "Feedback can only be given on a completed analysis.")
    primary, secondary = None, None
    if body.verdict == "corrected":
        if not body.primary_emotion:
            raise APIError(422, "validation_error", "Choose the emotion that fits better.")
        primary = normalize_emotion(body.primary_emotion)
        if not primary:
            raise APIError(422, "unknown_emotion", f"'{body.primary_emotion}' is not a supported emotion.")
        secondary = []
        for s in body.secondary_emotions or []:
            n = normalize_emotion(s)
            if not n:
                raise APIError(422, "unknown_emotion", f"'{s}' is not a supported emotion.")
            if n != primary and n not in secondary:
                secondary.append(n)
    c = EmotionCorrection(analysis_id=a.id, entry_id=e.id, user_id=user.id, verdict=body.verdict,
                          primary_emotion=primary, secondary_emotions=secondary, note=body.note)
    db.add(c)
    db.commit()
    db.refresh(a)
    return {"correction": _correction_out(c), "analysis": _analysis_out(a), "emotions": effective_emotions(a)}
