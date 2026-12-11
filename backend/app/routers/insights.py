import json
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.errors import APIError
from app.core.ratelimit import limiter
from app.db import get_db
from app.deps import get_current_user
from app.models import InterventionInteraction, User, utcnow
from app.services import insights as insights_service
from app.services import recommendations as rec_service
from app.services.gemini import GeminiError, GeminiService, gemini_http_error, get_gemini_service

router = APIRouter(tags=["insights"])


@router.get("/api/insights")
def get_insights(days: int = Query(30, ge=1, le=365), user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    return insights_service.compute(db, user, days)


SUMMARY_SYSTEM = """You write a short, warm summary of a person's emotional-wellness records for them.
You receive ONLY computed statistics as JSON. Rules:
- Use only facts present in the JSON. Do not invent events, causes, scores or trends.
- If data is sparse (sufficiency.enough_for_trends is false), say so plainly and keep it brief.
- Describe associations as associations, never as causes. Never diagnose.
- Stress: if stress.available is false, do not mention any stress level.
- 4-6 sentences, second person, gentle and specific. End with one small, optional suggestion."""


@router.post("/api/insights/summary")
def ai_summary(days: int = Query(30, ge=1, le=365), user: User = Depends(get_current_user),
               db: Session = Depends(get_db), gemini: GeminiService = Depends(get_gemini_service)):
    limiter.check(f"insight-summary:{user.id}", limit=10, window_seconds=3600)
    data = insights_service.compute(db, user, days)
    if data["sufficiency"]["days_with_data"] == 0:
        raise APIError(422, "no_data", "There is no data in this period to summarise yet.")
    # Only aggregated numbers are sent to Gemini: no journal text, no messages.
    payload = {k: data[k] for k in ("range", "sufficiency", "checkins", "journal", "assessments", "interventions",
                                    "association", "observations")}
    payload["stress"] = {"available": data["stress"]["available"], "count": data["stress"]["count"]}
    payload["timeline"] = data["timeline"][-31:]
    try:
        text, used_model = gemini.generate_text(system=SUMMARY_SYSTEM,
                                                contents=[{"role": "user", "text": json.dumps(payload, default=str)}],
                                                temperature=0.4, return_model=True)
    except GeminiError as exc:
        raise gemini_http_error(exc)
    return {"summary": text, "source": "ai_generated", "model": used_model,
            "based_on": "aggregated statistics only (no journal text or messages)"}


# ---------------- recommendations & interventions ----------------

class InterventionIn(BaseModel):
    activity_id: str
    action: Literal["started", "completed", "dismissed", "snoozed", "helped", "not_helpful"]
    source: Literal["nudge", "wellness", "chat", "dashboard"] = "wellness"
    reason: str | None = Field(None, max_length=300)
    snooze_minutes: int | None = Field(None, ge=5, le=24 * 60)


@router.get("/api/recommendations")
def recommendations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return rec_service.recommend(db, user)


@router.get("/api/recommendations/nudge")
def nudge(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return rec_service.pick_nudge(db, user)


@router.post("/api/interventions", status_code=201)
def record_intervention(body: InterventionIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.activity_id not in rec_service.ACTIVITIES:
        raise APIError(422, "unknown_activity", "Unknown activity.")
    from datetime import timedelta

    snooze_until = None
    if body.action == "snoozed":
        snooze_until = utcnow() + timedelta(minutes=body.snooze_minutes or 60)
    row = InterventionInteraction(user_id=user.id, activity_id=body.activity_id, source=body.source,
                                  action=body.action, reason=body.reason, snooze_until=snooze_until)
    db.add(row)
    db.flush()
    xp = 0
    if row.action == "completed":
        from app.services import gamification

        xp = gamification.award_event(db, user, "wellness", row.id)
    db.commit()
    return {"id": row.id, "activity_id": row.activity_id, "action": row.action, "xp_gained": xp}


@router.get("/api/interventions")
def intervention_history(limit: int = Query(50, ge=1, le=200), user: User = Depends(get_current_user),
                         db: Session = Depends(get_db)):
    from sqlalchemy import select

    from app.core.timeutil import iso

    rows = db.scalars(select(InterventionInteraction).where(InterventionInteraction.user_id == user.id)
                      .order_by(InterventionInteraction.created_at.desc()).limit(limit)).all()
    return {"items": [{"id": r.id, "activity_id": r.activity_id,
                       "title": rec_service.ACTIVITIES.get(r.activity_id, {}).get("title", r.activity_id),
                       "action": r.action, "source": r.source, "reason": r.reason, "created_at": iso(r.created_at)}
                      for r in rows]}
