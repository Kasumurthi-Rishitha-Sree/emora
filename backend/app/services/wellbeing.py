"""Messages to trusted contacts outside SOS.

1. Strain check-in (automatic, opt-in per contact): a gentle "please check in" email when the
   strain estimate has stayed high across several sessions on different days. Never includes
   scores or any content.
2. Crisis alert:
   - automatic (no tap needed): when the chat or a live session detects suicide/self-harm language,
     every confirmed contact is emailed at once, unless the user turned "crisis alerts" off for
     that contact; at most once per hour;
   - manual: the user taps "Let my trusted contacts know" (all confirmed, enabled contacts).
   Never includes what the user wrote.

All are rate-limited, logged in wellbeing_alerts, and reported back to the user.
"""

from __future__ import annotations

import logging
import time
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import APIError
from app.core.timeutil import as_utc
from app.db import SessionLocal
from app.models import AssessmentSession, TrustedContact, User, WellbeingAlert, utcnow
from app.services.email import EmailProvider, get_email_provider
from app.services.strain import HIGH

log = logging.getLogger("emora.wellbeing")

CHECKIN_WINDOW = timedelta(days=7)
CHECKIN_MIN_SESSIONS = 3
CHECKIN_MIN_DAYS = 2
CHECKIN_COOLDOWN = timedelta(days=3)
CRISIS_MANUAL_COOLDOWN = timedelta(minutes=10)
CRISIS_AUTO_COOLDOWN = timedelta(hours=1)
RETRY_DELAYS = (2, 5)


def contacts_for(db: Session, user_id: str, kind: str) -> list[TrustedContact]:
    q = select(TrustedContact).where(TrustedContact.user_id == user_id, TrustedContact.notify_enabled.is_(True),
                                     TrustedContact.verification_status == "verified")
    if kind == "strain_checkin":
        q = q.where(TrustedContact.notify_on_strain.is_(True))
    elif kind == "crisis_auto":
        q = q.where(TrustedContact.notify_on_crisis.is_(True))
    return list(db.scalars(q.order_by(TrustedContact.priority, TrustedContact.created_at)).all())


def _last(db: Session, user_id: str, kinds: tuple[str, ...]) -> WellbeingAlert | None:
    return db.scalar(select(WellbeingAlert).where(WellbeingAlert.user_id == user_id, WellbeingAlert.kind.in_(kinds))
                     .order_by(WellbeingAlert.created_at.desc()).limit(1))


def _recent(db: Session, user_id: str, kinds: tuple[str, ...], within: timedelta) -> bool:
    last = _last(db, user_id, kinds)
    return bool(last and as_utc(last.created_at) > utcnow() - within)


def compose(kind: str, user: User, contact_name: str, trigger: dict | None = None) -> tuple[str, str]:
    name = user.display_name
    if kind == "meetup_overdue":
        t = trigger or {}
        return (f"Please check on {name}", (
            f"Hi {contact_name},\n\n"
            f"{name} went to a group meetup through EMORA (\"{t.get('title', 'a meetup')}\", in {t.get('area', 'a public place')}) "
            f"that ended at {t.get('ended', 'earlier today')}. They checked in there but have not yet marked themselves "
            f"home safe.\n\nIt is probably nothing, but please call or message them to make sure they are okay. "
            f"If you cannot reach them and are worried, call 112 (emergency, India).\n\n"
            f"- EMORA (you received this because {name} added you as a trusted contact)"))
    if kind == "strain_checkin":
        return (f"A friendly nudge about {name}", (
            f"Hi {contact_name},\n\n"
            f"{name} has had a few tough days recently and asked EMORA to let you know when that happens. "
            f"A call, a message or some time together might really help.\n\n"
            f"This is not an emergency alert, and no personal details are shared.\n\n"
            f"- EMORA (you received this because {name} added you as a trusted contact and turned on "
            f"check-in messages for you)"))
    how = ("because they tapped \"let my trusted contacts know\"" if kind == "crisis_manual"
           else "automatically, because something they told EMORA suggests they may be at risk of harming themselves")
    return (f"{name} may need you right now", (
        f"Hi {contact_name},\n\n"
        f"{name} may be going through a very hard time right now and could really use someone. "
        f"Please reach out to them now: call them, or go to them if you can.\n\n"
        f"If you believe they are in immediate danger, call 112 (emergency, India). "
        f"Tele-MANAS (14416, free, 24x7) can also support them and advise you on how to help.\n\n"
        f"- EMORA, sent {how}. Nothing they wrote is shared."))


def _create(db: Session, user: User, kind: str, contacts: list[TrustedContact], trigger: dict) -> WellbeingAlert:
    alert = WellbeingAlert(user_id=user.id, kind=kind, status="sending" if contacts else "no_contacts",
                           recipients=[{"contact_id": c.id, "name": c.name, "status": "queued", "error": None}
                                       for c in contacts], trigger=trigger)
    db.add(alert)
    db.commit()
    return alert


def deliver(alert_id: str, provider: EmailProvider | None = None, sleep=time.sleep) -> None:
    """Background: send each queued message with up to 3 attempts for transient errors."""
    provider = provider or get_email_provider()
    db = SessionLocal()
    try:
        alert = db.get(WellbeingAlert, alert_id)
        if not alert or alert.status != "sending":
            return
        user = db.get(User, alert.user_id)
        out = []
        for r in alert.recipients or []:
            c = db.get(TrustedContact, r["contact_id"])
            if not c:
                out.append({**r, "status": "not_sent", "error": "contact removed"})
                continue
            subject, text = compose(alert.kind, user, c.name, alert.trigger)
            res = None
            for attempt in range(1 + len(RETRY_DELAYS)):
                res = provider.send(c.email, subject, text, reply_to=user.email)
                if res.status != "failed" or not res.transient or attempt == len(RETRY_DELAYS):
                    break
                sleep(RETRY_DELAYS[attempt])
            out.append({**r, "status": res.status, "error": (res.error or None) and res.error[:200]})
        accepted = sum(1 for r in out if r["status"] == "provider_accepted")
        alert.recipients = out
        alert.status = "sent" if accepted == len(out) else "partially_sent" if accepted else "failed"
        db.commit()
        log.info("wellbeing alert=%s kind=%s status=%s", alert.id, alert.kind, alert.status)
    except Exception:  # noqa: BLE001
        log.exception("wellbeing delivery crashed alert=%s", alert_id)
        db.rollback()
        a = db.get(WellbeingAlert, alert_id)
        if a and a.status == "sending":
            a.status = "failed"
            db.commit()
    finally:
        db.close()


def alert_out(a: WellbeingAlert) -> dict:
    from app.core.timeutil import iso

    return {"id": a.id, "kind": a.kind, "status": a.status, "created_at": iso(a.created_at),
            "recipients": [{"name": r["name"], "status": r["status"]} for r in (a.recipients or [])]}


# --- crisis -----------------------------------------------------------------------------------
def crisis_manual(db: Session, user: User) -> WellbeingAlert:
    if _recent(db, user.id, ("crisis_manual",), CRISIS_MANUAL_COOLDOWN):
        raise APIError(429, "alert_recently_sent", "Your trusted contacts were alerted a few minutes ago.",
                       {"retry_after_minutes": int(CRISIS_MANUAL_COOLDOWN.total_seconds() // 60)})
    contacts = contacts_for(db, user.id, "crisis_manual")
    if not contacts:
        raise APIError(409, "no_verified_contacts",
                       "You have no confirmed trusted contacts yet. Please call Tele-MANAS (14416) or 112.")
    return _create(db, user, "crisis_manual", contacts, {"source": "user_tap"})


def maybe_crisis_auto(db: Session, user: User, flag: str, source: str) -> WellbeingAlert | None:
    """Automatic crisis alert to every confirmed contact with crisis alerts on, at most once per hour."""
    from app.services.safety import CRISIS_FLAGS

    if flag not in CRISIS_FLAGS:
        return None
    contacts = contacts_for(db, user.id, "crisis_auto")
    if not contacts or _recent(db, user.id, ("crisis_auto",), CRISIS_AUTO_COOLDOWN):
        return None
    return _create(db, user, "crisis_auto", contacts, {"flag": flag, "source": source})


# --- strain check-in ----------------------------------------------------------------------------
def maybe_strain_checkin(db: Session, user: User) -> WellbeingAlert | None:
    """Called after a session is saved. Sends only if strain was high in at least 3 saved sessions
    on at least 2 different days within 7 days, no check-in in the last 3 days, and at least one
    contact opted in."""
    since = utcnow() - CHECKIN_WINDOW
    sessions = db.scalars(select(AssessmentSession).where(
        AssessmentSession.user_id == user.id, AssessmentSession.status == "completed",
        AssessmentSession.completed_at >= since)).all()
    high = [s for s in sessions if ((s.consolidated or {}).get("strain") or {}).get("score") is not None
            and s.consolidated["strain"]["score"] >= HIGH]
    days = {as_utc(s.completed_at).date() for s in high}
    if len(high) < CHECKIN_MIN_SESSIONS or len(days) < CHECKIN_MIN_DAYS:
        return None
    if _recent(db, user.id, ("strain_checkin",), CHECKIN_COOLDOWN):
        return None
    contacts = contacts_for(db, user.id, "strain_checkin")
    if not contacts:
        return None
    return _create(db, user, "strain_checkin", contacts,
                   {"high_sessions": len(high), "days": len(days), "window_days": CHECKIN_WINDOW.days})


def settings_summary() -> dict:
    return {"strain_high": HIGH, "checkin_min_sessions": CHECKIN_MIN_SESSIONS, "checkin_min_days": CHECKIN_MIN_DAYS,
            "checkin_window_days": CHECKIN_WINDOW.days, "checkin_cooldown_days": CHECKIN_COOLDOWN.days,
            "crisis_auto_cooldown_minutes": int(CRISIS_AUTO_COOLDOWN.total_seconds() // 60),
            "email_configured": get_email_provider().configured}
