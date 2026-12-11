from datetime import timedelta

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import APIError, not_found
from app.core.timeutil import iso
from app.db import get_db
from app.deps import get_current_user
from app.models import CheckIn, User, utcnow
from app.services.emotion_analysis import normalize_emotion

router = APIRouter(prefix="/api/checkins", tags=["checkins"])


class CheckInIn(BaseModel):
    emotions: list[str] = Field(min_length=1, max_length=5)
    intensity: int | None = Field(None, ge=1, le=5)
    note: str | None = Field(None, max_length=1000)


def checkin_out(c: CheckIn) -> dict:
    return {"id": c.id, "emotions": c.emotions, "intensity": c.intensity, "note": c.note,
            "created_at": iso(c.created_at)}


@router.post("", status_code=201)
def create_checkin(body: CheckInIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    emotions: list[str] = []
    for raw in body.emotions:
        n = normalize_emotion(raw)
        if not n:
            raise APIError(422, "unknown_emotion", f"'{raw}' is not a supported emotion.")
        if n not in emotions:
            emotions.append(n)
    c = CheckIn(user_id=user.id, emotions=emotions, intensity=body.intensity,
                note=(body.note or "").strip() or None)
    db.add(c)
    db.flush()
    from app.services import gamification

    xp = gamification.award_event(db, user, "checkin", c.id)
    db.commit()
    return {**checkin_out(c), "xp_gained": xp}


@router.get("")
def list_checkins(days: int = Query(30, ge=1, le=365), user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    since = utcnow() - timedelta(days=days)
    rows = db.scalars(select(CheckIn).where(CheckIn.user_id == user.id, CheckIn.created_at >= since)
                      .order_by(CheckIn.created_at.desc())).all()
    return {"items": [checkin_out(c) for c in rows]}


@router.delete("/{checkin_id}", status_code=204)
def delete_checkin(checkin_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = db.get(CheckIn, checkin_id)
    if not c or c.user_id != user.id:
        raise not_found("Check-in")
    db.delete(c)
    db.commit()
