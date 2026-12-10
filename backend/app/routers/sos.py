from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import APIError, not_found
from app.core.ratelimit import limiter
from app.core.timeutil import as_utc, iso
from app.db import get_db
from app.deps import get_current_user
from app.models import EmergencyEvent, NotificationAttempt, User, utcnow
from app.services.audit import audit
from app.services.email import EmailProvider, get_email_provider
from app.services.safety import CRISIS_RESOURCES
from app.services.sos import dispatch_alerts, dispatch_followups, eligible_contacts, map_link, purge_old_locations

router = APIRouter(prefix="/api/sos", tags=["sos"])

DUPLICATE_WINDOW = timedelta(seconds=60)


class LocationIn(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    accuracy_m: float | None = Field(None, ge=0, le=100000)


class ActivateIn(BaseModel):
    location: LocationIn | None = None
    location_status: Literal["granted", "denied", "unavailable", "unsupported", "timeout", "not_requested"] = "not_requested"


STATUS_TEXT = {
    "sending": "Sending alerts to your trusted contacts…",
    "sent": "Alerts were handed to the email provider for all your contacts. Delivery to their inbox cannot be confirmed.",
    "partially_sent": "Some alerts were handed to the email provider, but some failed. See details below.",
    "failed": "Alerts could not be sent. Please call your contacts or emergency services directly.",
    "no_contacts": "No confirmed trusted contacts with alerts turned on. Nobody was notified.",
    "cancelled": "SOS cancelled.",
    "resolved": "Marked as safe.",
}


def _attempt_out(a: NotificationAttempt) -> dict:
    return {"id": a.id, "contact_name": a.contact_name, "contact_email": a.contact_email, "kind": a.kind,
            "channel": a.channel, "status": a.status, "delivery_status": a.delivery_status, "provider": a.provider,
            "attempt_count": a.attempt_count, "last_error": a.last_error, "updated_at": iso(a.updated_at)}


def event_out(e: EmergencyEvent, extra: dict | None = None) -> dict:
    alerts = [a for a in e.attempts if a.kind == "alert"]
    out = {
        "id": e.id, "status": e.status, "status_text": STATUS_TEXT.get(e.status, e.status),
        "created_at": iso(e.created_at), "updated_at": iso(e.updated_at),
        "cancelled_at": iso(e.cancelled_at), "resolved_at": iso(e.resolved_at),
        "location_status": e.location_status,
        "location": ({"lat": e.location_lat, "lng": e.location_lng, "accuracy_m": e.location_accuracy_m,
                      "map_url": map_link(e.location_lat, e.location_lng)} if e.location_lat is not None else None),
        "summary": {"contacts": len(alerts),
                    "provider_accepted": sum(1 for a in alerts if a.status == "provider_accepted"),
                    "failed": sum(1 for a in alerts if a.status == "failed"),
                    "not_sent": sum(1 for a in alerts if a.status == "not_sent"),
                    "pending": sum(1 for a in alerts if a.status in ("queued", "sending")),
                    "delivery_confirmed": sum(1 for a in alerts if a.delivery_status == "delivered")},
        "notifications": [_attempt_out(a) for a in e.attempts],
        "emergency_numbers": CRISIS_RESOURCES,
    }
    if extra:
        out.update(extra)
    return out


def _get(db: Session, user: User, eid: str) -> EmergencyEvent:
    e = db.get(EmergencyEvent, eid)
    if not e or e.user_id != user.id:
        raise not_found("Emergency event")
    return e


@router.get("/readiness")
def readiness(user: User = Depends(get_current_user), db: Session = Depends(get_db),
              provider: EmailProvider = Depends(get_email_provider)):
    from app.models import TrustedContact

    all_contacts = db.scalars(select(TrustedContact).where(TrustedContact.user_id == user.id)).all()
    ready = eligible_contacts(db, user.id)
    return {"email_provider": provider.name, "email_configured": provider.configured,
            "contacts_total": len(all_contacts), "contacts_ready": len(ready),
            "ready_contacts": [{"name": c.name, "email": c.email} for c in ready],
            "emergency_numbers": CRISIS_RESOURCES}


@router.post("/activate", status_code=201)
def activate(body: ActivateIn, background: BackgroundTasks,
             idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=8, max_length=64),
             user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    limiter.check(f"sos:{user.id}", limit=10, window_seconds=3600)
    existing = db.scalar(select(EmergencyEvent).where(EmergencyEvent.user_id == user.id,
                                                      EmergencyEvent.idempotency_key == idempotency_key))
    if existing:  # same request retried (double click, network retry): no new event, no new emails
        return JSONResponse(status_code=200, content=event_out(existing, {"duplicate": True}))
    recent = db.scalar(select(EmergencyEvent).where(
        EmergencyEvent.user_id == user.id, EmergencyEvent.status.in_(("sending", "sent", "partially_sent")),
        EmergencyEvent.created_at >= utcnow() - DUPLICATE_WINDOW).order_by(EmergencyEvent.created_at.desc()))
    if recent:
        return JSONResponse(status_code=200, content=event_out(recent, {"duplicate": True}))

    purge_old_locations(db)
    contacts = eligible_contacts(db, user.id)
    loc = body.location if body.location_status == "granted" else None
    event = EmergencyEvent(
        user_id=user.id, idempotency_key=idempotency_key, status="sending" if contacts else "no_contacts",
        location_status=body.location_status if (loc or body.location_status != "granted") else "unavailable",
        location_lat=loc.lat if loc else None, location_lng=loc.lng if loc else None,
        location_accuracy_m=loc.accuracy_m if loc else None,
    )
    db.add(event)
    db.flush()
    for c in contacts:
        db.add(NotificationAttempt(event_id=event.id, contact_id=c.id, contact_name=c.name, contact_email=c.email,
                                   kind="alert"))
    audit(db, user.id, "sos_activated", event_id=event.id, contacts=len(contacts), location=event.location_status)
    db.commit()
    db.refresh(event)
    if contacts:
        background.add_task(dispatch_alerts, event.id)
    return event_out(event)


@router.get("/events")
def list_events(limit: int = Query(20, ge=1, le=100), user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    rows = db.scalars(select(EmergencyEvent).where(EmergencyEvent.user_id == user.id)
                      .order_by(EmergencyEvent.created_at.desc()).limit(limit)).all()
    return {"items": [event_out(e) for e in rows]}


@router.get("/{eid}")
def get_event(eid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return event_out(_get(db, user, eid))


def _followup(db: Session, e: EmergencyEvent, kind: str) -> int:
    alerted = [a for a in e.attempts if a.kind == "alert" and a.status in ("provider_accepted", "sending")]
    for a in alerted:
        db.add(NotificationAttempt(event_id=e.id, contact_id=a.contact_id, contact_name=a.contact_name,
                                   contact_email=a.contact_email, kind=kind))
    return len(alerted)


@router.post("/{eid}/cancel")
def cancel(eid: str, background: BackgroundTasks, user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    e = _get(db, user, eid)
    if e.status in ("cancelled", "resolved"):
        raise APIError(409, "already_closed", f"This SOS is already {e.status}.")
    e.status, e.cancelled_at, e.updated_at = "cancelled", utcnow(), utcnow()
    n = _followup(db, e, "cancellation")
    audit(db, user.id, "sos_cancelled", event_id=e.id)
    db.commit()
    db.refresh(e)
    if n:
        background.add_task(dispatch_followups, e.id, "cancellation")
    return event_out(e, {"followups_queued": n})


@router.post("/{eid}/resolve")
def resolve(eid: str, background: BackgroundTasks, user: User = Depends(get_current_user),
            db: Session = Depends(get_db)):
    e = _get(db, user, eid)
    if e.status in ("cancelled", "resolved"):
        raise APIError(409, "already_closed", f"This SOS is already {e.status}.")
    e.status, e.resolved_at, e.updated_at = "resolved", utcnow(), utcnow()
    n = _followup(db, e, "resolved")
    audit(db, user.id, "sos_resolved", event_id=e.id)
    db.commit()
    db.refresh(e)
    if n:
        background.add_task(dispatch_followups, e.id, "resolved")
    return event_out(e, {"followups_queued": n})


@router.post("/{eid}/retry")
def retry_failed(eid: str, background: BackgroundTasks, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    """Re-send alerts that failed (e.g. provider was down). Accepted alerts are not re-sent."""
    e = _get(db, user, eid)
    if e.status not in ("failed", "partially_sent"):
        raise APIError(409, "nothing_to_retry", "There are no failed alerts to retry for this SOS.")
    limiter.check(f"sos-retry:{eid}", limit=5, window_seconds=600)
    if as_utc(e.created_at) < utcnow() - timedelta(hours=6):
        raise APIError(409, "too_old", "This SOS is too old to retry. Start a new SOS if you need help.")
    failed = [a for a in e.attempts if a.kind == "alert" and a.status in ("failed", "not_sent")]
    for a in failed:
        a.status, a.attempt_count, a.last_error = "queued", 0, None
    e.status, e.updated_at = "sending", utcnow()
    db.commit()
    db.refresh(e)
    background.add_task(dispatch_alerts, e.id)
    return event_out(e)
