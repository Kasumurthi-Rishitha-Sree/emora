"""Emergency notification workflow. Independent of Gemini, ML models and maps."""

import logging
import time
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.timeutil import as_utc, safe_zone
from app.db import SessionLocal
from app.models import EmergencyEvent, NotificationAttempt, TrustedContact, User, utcnow
from app.services.email import EmailProvider, get_email_provider

log = logging.getLogger("emora.sos")

ACTIVE = ("sending", "sent", "partially_sent", "failed", "no_contacts")
RETRY_DELAYS = [2.0, 5.0, 10.0]


def map_link(lat: float | None, lng: float | None) -> str | None:
    if lat is None or lng is None:
        return None
    return f"https://www.google.com/maps?q={lat:.6f},{lng:.6f}"


def purge_old_locations(db: Session) -> None:
    """Precise location is kept only for the retention period."""
    cutoff = utcnow() - timedelta(days=get_settings().location_retention_days)
    db.execute(update(EmergencyEvent).where(EmergencyEvent.created_at < cutoff, EmergencyEvent.location_lat.is_not(None))
               .values(location_lat=None, location_lng=None, location_accuracy_m=None, location_status="purged"))


def eligible_contacts(db: Session, user_id: str) -> list[TrustedContact]:
    return list(db.scalars(select(TrustedContact).where(
        TrustedContact.user_id == user_id, TrustedContact.notify_enabled.is_(True),
        TrustedContact.verification_status == "verified").order_by(TrustedContact.priority)))


def _compose(kind: str, user: User, event: EmergencyEvent) -> tuple[str, str]:
    zone = safe_zone(user.timezone)
    when = as_utc(event.created_at).astimezone(zone).strftime("%d %b %Y, %I:%M %p %Z")
    if kind == "alert":
        link = map_link(event.location_lat, event.location_lng)
        if link:
            loc = f"Location shared at that moment: {link}"
            if event.location_accuracy_m:
                loc += f" (accuracy about {round(event.location_accuracy_m)} m)"
        else:
            loc = "Location: not available (not shared or could not be determined)."
        custom = (user.sos_message or "").strip()
        subject = f"SOS from {user.display_name}: they have asked for help"
        text = (
            f"{user.display_name} pressed the SOS button in EMORA at {when}.\n\n"
            + (f"Their message: \"{custom}\"\n\n" if custom else "")
            + f"{loc}\n\n"
            f"Please try to reach {user.display_name} directly right away (their email: {user.email}). "
            f"If you believe they are in immediate danger, call emergency services (112 in India).\n\n"
            f"Event reference: {event.id}\n\n"
            f"You received this because {user.display_name} added you as a trusted contact and you confirmed. "
            f"EMORA is not an emergency service and cannot dispatch help."
        )
    elif kind == "cancellation":
        subject = f"Update from {user.display_name}: SOS cancelled"
        text = (f"{user.display_name} cancelled the SOS alert sent at {when}. It may have been pressed by mistake. "
                f"If you are unsure, consider checking in with them.\n\nEvent reference: {event.id}")
    else:
        subject = f"Update from {user.display_name}: they are safe now"
        text = (f"{user.display_name} has marked the SOS alert from {when} as resolved and says they are safe now.\n\n"
                f"Event reference: {event.id}")
    return subject, text


def _deliver(db: Session, attempt: NotificationAttempt, user: User, event: EmergencyEvent,
             provider: EmailProvider, sleep=time.sleep) -> None:
    subject, text = _compose(attempt.kind, user, event)
    max_attempts = max(1, get_settings().sos_max_attempts)
    while attempt.attempt_count < max_attempts:
        attempt.status = "sending"
        attempt.attempt_count += 1
        attempt.updated_at = utcnow()
        db.commit()
        r = provider.send(attempt.contact_email, subject, text, reply_to=user.email)
        attempt.provider = r.provider
        attempt.updated_at = utcnow()
        if r.status == "provider_accepted":
            attempt.status, attempt.provider_message_id, attempt.last_error = "provider_accepted", r.message_id, None
            db.commit()
            return
        attempt.last_error = (r.error or "unknown error")[:300]
        if r.status == "not_sent":
            attempt.status = "not_sent"
            db.commit()
            return
        attempt.status = "failed"
        db.commit()
        if not r.transient or attempt.attempt_count >= max_attempts:
            return
        sleep(RETRY_DELAYS[min(attempt.attempt_count - 1, len(RETRY_DELAYS) - 1)])


def _summarise(event: EmergencyEvent) -> str:
    alerts = [a for a in event.attempts if a.kind == "alert"]
    if not alerts:
        return "no_contacts"
    accepted = sum(1 for a in alerts if a.status == "provider_accepted")
    if accepted == len(alerts):
        return "sent"
    if accepted:
        return "partially_sent"
    return "failed"


def dispatch_alerts(event_id: str, provider: EmailProvider | None = None, sleep=time.sleep) -> None:
    """Runs after the activation response; uses its own DB session."""
    provider = provider or get_email_provider()
    db = SessionLocal()
    try:
        event = db.get(EmergencyEvent, event_id)
        if not event:
            return
        user = db.get(User, event.user_id)
        for a in [a for a in event.attempts if a.kind == "alert" and a.status == "queued"]:
            db.refresh(event)
            if event.status == "cancelled":  # user cancelled while we were sending
                a.status, a.last_error = "not_sent", "SOS was cancelled before this alert was sent."
                db.commit()
                continue
            _deliver(db, a, user, event, provider, sleep)
        db.refresh(event)
        if event.status == "sending":
            event.status = _summarise(event)
            event.updated_at = utcnow()
            db.commit()
        log.info("sos event=%s dispatched status=%s", event.id, event.status)
    except Exception:  # noqa: BLE001
        log.exception("sos dispatch crashed for event=%s", event_id)
        try:
            db.rollback()
            event = db.get(EmergencyEvent, event_id)
            if event and event.status == "sending":
                for a in event.attempts:
                    if a.status in ("queued", "sending"):
                        a.status, a.last_error = "failed", "Internal error while sending."
                event.status = _summarise(event)
                db.commit()
        except Exception:  # noqa: BLE001
            log.exception("could not record sos dispatch failure")
    finally:
        db.close()


def dispatch_followups(event_id: str, kind: str, provider: EmailProvider | None = None, sleep=time.sleep) -> None:
    """Tell contacts who were actually alerted that the SOS was cancelled or resolved."""
    provider = provider or get_email_provider()
    db = SessionLocal()
    try:
        event = db.get(EmergencyEvent, event_id)
        if not event:
            return
        user = db.get(User, event.user_id)
        for a in [a for a in event.attempts if a.kind == kind and a.status == "queued"]:
            _deliver(db, a, user, event, provider, sleep)
    except Exception:  # noqa: BLE001
        log.exception("sos follow-up crashed for event=%s", event_id)
    finally:
        db.close()
