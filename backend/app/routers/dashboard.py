from datetime import timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.timeutil import as_utc, iso, safe_zone
from app.db import get_db
from app.deps import get_current_user
from app.models import AssessmentSession, CheckIn, JournalEntry, TrustedContact, User, utcnow
from app.routers.checkins import checkin_out
from app.routers.journal import effective_emotions
from app.services import insights as insights_service
from app.services.model_registry import stress_slot
from app.services.sos import eligible_contacts

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("")
def dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Each section is computed independently; an empty section is reported as empty, not as zero activity."""
    zone = safe_zone(user.timezone)
    today = utcnow().astimezone(zone).date()

    latest_ci = db.scalar(select(CheckIn).where(CheckIn.user_id == user.id).order_by(CheckIn.created_at.desc()))
    checked_in_today = bool(latest_ci and as_utc(latest_ci.created_at).astimezone(zone).date() == today)

    # check-in streak (consecutive local days ending today or yesterday)
    days = {as_utc(c).astimezone(zone).date() for c in db.scalars(
        select(CheckIn.created_at).where(CheckIn.user_id == user.id).order_by(CheckIn.created_at.desc()).limit(400))}
    streak = 0
    d = today if today in days else today - timedelta(days=1)
    while d in days:
        streak += 1
        d -= timedelta(days=1)

    entries = db.scalars(select(JournalEntry).where(JournalEntry.user_id == user.id)
                         .order_by(JournalEntry.updated_at.desc()).limit(3)).all()
    journal_total = db.scalar(select(func.count()).select_from(JournalEntry).where(JournalEntry.user_id == user.id))
    recent_journal = []
    for e in entries:
        done = [a for a in e.analyses if a.status == "completed"]
        recent_journal.append({"id": e.id, "title": e.title or "Untitled", "status": e.status,
                               "updated_at": iso(e.updated_at), "preview": e.content[:120],
                               "emotions": effective_emotions(done[-1]) if done else None})

    last_assessment = db.scalar(select(AssessmentSession).where(AssessmentSession.user_id == user.id,
                                                                AssessmentSession.status == "completed")
                                .order_by(AssessmentSession.completed_at.desc()))
    week = insights_service.compute(db, user, 7)
    contacts_total = db.scalar(select(func.count()).select_from(TrustedContact).where(TrustedContact.user_id == user.id))
    return {
        "user": {"display_name": user.display_name},
        "checkin": {"today": checked_in_today, "latest": checkin_out(latest_ci) if latest_ci else None,
                    "streak_days": streak},
        "journal": {"total": journal_total, "recent": recent_journal},
        "last_assessment": ({"id": last_assessment.id, "completed_at": iso(last_assessment.completed_at),
                             "summary": (last_assessment.consolidated or {}).get("summary"),
                             "fusion": (last_assessment.consolidated or {}).get("fusion"),
                             "strain": (last_assessment.consolidated or {}).get("strain"),
                             "comparison": ((last_assessment.consolidated or {}).get("personal") or {}).get("comparison")}
                            if last_assessment else None),
        "stress": stress_slot.status().as_dict(),
        "week": {"sufficiency": week["sufficiency"], "checkin_emotions": week["checkins"]["emotion_frequency"][:5],
                 "journal_emotions": week["journal"]["emotion_frequency"][:5], "timeline": week["timeline"],
                 "observations": week["observations"]},
        "safety_net": {"contacts_total": contacts_total, "contacts_ready": len(eligible_contacts(db, user.id))},
    }
