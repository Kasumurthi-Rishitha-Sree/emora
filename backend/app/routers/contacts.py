import html

from fastapi import APIRouter, BackgroundTasks, Depends
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import APIError, not_found
from app.core.ratelimit import limiter
from app.core.security import new_url_token, sha256_hex
from app.core.timeutil import iso
from app.db import get_db
from app.deps import get_current_user
from app.models import TrustedContact, User, WellbeingAlert, utcnow
from app.services.audit import audit
from app.services.email import EmailProvider, get_email_provider
from app.services import wellbeing

router = APIRouter(prefix="/api/contacts", tags=["contacts"])

MAX_CONTACTS = 10

SHARED_INFO = [
    "Your display name and account email address",
    "The time you pressed SOS",
    "Your custom SOS message, if you wrote one",
    "A map link to your location, only if you allow location access at that moment",
]
NOT_SHARED = ["Journal entries", "Conversations with EMORA", "Check-ins, assessments or any emotion data"]
CHECKIN_INFO = ("Optional, per contact. A gentle 'please check in' email when your strain estimate stays high in "
                "several sessions on different days (at most once every 3 days). No scores or details are shared.")
CRISIS_INFO = ("On for every confirmed contact unless you turn it off. If you talk to EMORA about suicide or harming "
               "yourself, they are emailed immediately, with no tap needed, and asked to reach out to you (at most once "
               "an hour). Nothing you wrote is shared.")


class ContactIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    relationship: str | None = Field(None, max_length=60)
    priority: int = Field(1, ge=1, le=10)
    notify_enabled: bool = True
    notify_on_strain: bool = False
    notify_on_crisis: bool = True


class ContactUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=100)
    email: EmailStr | None = None
    relationship: str | None = Field(None, max_length=60)
    priority: int | None = Field(None, ge=1, le=10)
    notify_enabled: bool | None = None
    notify_on_strain: bool | None = None
    notify_on_crisis: bool | None = None


def contact_out(c: TrustedContact) -> dict:
    return {"id": c.id, "name": c.name, "email": c.email, "relationship": c.relationship_label,
            "priority": c.priority, "notify_enabled": c.notify_enabled,
            "verification_status": c.verification_status, "verification_sent_at": iso(c.verification_sent_at),
            "verification_error": c.verification_error, "verified_at": iso(c.verified_at),
            "will_receive_sos": c.notify_enabled and c.verification_status == "verified",
            "notify_on_strain": c.notify_on_strain, "notify_on_crisis": c.notify_on_crisis,
            "created_at": iso(c.created_at)}


def _get(db: Session, user: User, cid: str) -> TrustedContact:
    c = db.get(TrustedContact, cid)
    if not c or c.user_id != user.id:
        raise not_found("Contact")
    return c


def _send_verification(c: TrustedContact, user: User, provider: EmailProvider) -> None:
    token, token_hash = new_url_token()
    base = get_settings().public_api_url.rstrip("/")
    link = f"{base}/api/contacts/verify/{token}"
    text = (
        f"Hello {c.name},\n\n"
        f"{user.display_name} ({user.email}) would like to add you as a trusted contact in EMORA, an emotional "
        f"wellness app.\n\n"
        f"If you agree, EMORA will email you if {user.display_name} presses the SOS button. That email contains their "
        f"name, the time, an optional message and, only if they allow it, a map link to their location. EMORA will "
        f"also email you right away if {user.display_name} talks to it about suicide or harming themselves, asking "
        f"you to reach out. These emails never contain journal entries, messages or other private wellness data.\n\n"
        f"Confirm: {link}\n"
        f"Decline: {link}?decline=1\n\n"
        f"If you did not expect this, you can ignore this email and you will not be contacted.\n"
        f"EMORA is not an emergency service. In an emergency in India, call 112."
    )
    result = provider.send(c.email, f"{user.display_name} wants to add you as a trusted contact on EMORA", text,
                           reply_to=user.email)
    if result.status == "provider_accepted":
        c.verification_token_hash = token_hash
        c.verification_status = "pending"
        c.verification_sent_at = utcnow()
        c.verification_error = None
    else:
        c.verification_error = result.error
    c.updated_at = utcnow()


@router.get("")
def list_contacts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(TrustedContact).where(TrustedContact.user_id == user.id)
                      .order_by(TrustedContact.priority, TrustedContact.created_at)).all()
    return {"items": [contact_out(c) for c in rows], "shared_during_sos": SHARED_INFO,
            "never_shared": NOT_SHARED, "checkin_info": CHECKIN_INFO, "crisis_info": CRISIS_INFO}


@router.post("/crisis-alert", status_code=202)
def crisis_alert(background: BackgroundTasks, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """One tap: ask every confirmed, enabled trusted contact to reach out now. Shares no content."""
    alert = wellbeing.crisis_manual(db, user)
    audit(db, user.id, "crisis_alert_manual", alert_id=alert.id)
    db.commit()
    background.add_task(wellbeing.deliver, alert.id)
    return wellbeing.alert_out(alert)


@router.get("/alerts")
def list_alerts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(WellbeingAlert).where(WellbeingAlert.user_id == user.id)
                      .order_by(WellbeingAlert.created_at.desc()).limit(20)).all()
    return {"items": [wellbeing.alert_out(a) for a in rows]}


@router.post("", status_code=201)
def add_contact(body: ContactIn, user: User = Depends(get_current_user), db: Session = Depends(get_db),
                provider: EmailProvider = Depends(get_email_provider)):
    count = len(db.scalars(select(TrustedContact.id).where(TrustedContact.user_id == user.id)).all())
    if count >= MAX_CONTACTS:
        raise APIError(422, "too_many_contacts", f"You can add up to {MAX_CONTACTS} trusted contacts.")
    email = body.email.lower()
    if email == user.email:
        raise APIError(422, "own_email", "A trusted contact must be someone other than you.")
    if db.scalar(select(TrustedContact).where(TrustedContact.user_id == user.id, TrustedContact.email == email)):
        raise APIError(409, "duplicate_contact", "This email is already one of your trusted contacts.")
    c = TrustedContact(user_id=user.id, name=body.name.strip(), email=email, relationship_label=body.relationship,
                       priority=body.priority, notify_enabled=body.notify_enabled,
                       notify_on_strain=body.notify_on_strain, notify_on_crisis=body.notify_on_crisis)
    db.add(c)
    db.flush()
    _send_verification(c, user, provider)
    audit(db, user.id, "contact_added", contact_id=c.id)
    db.commit()
    return contact_out(c)


@router.patch("/{cid}")
def update_contact(cid: str, body: ContactUpdate, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db), provider: EmailProvider = Depends(get_email_provider)):
    c = _get(db, user, cid)
    data = body.model_dump(exclude_unset=True)
    if "email" in data and data["email"] and data["email"].lower() != c.email:
        new_email = data["email"].lower()
        if new_email == user.email:
            raise APIError(422, "own_email", "A trusted contact must be someone other than you.")
        if db.scalar(select(TrustedContact).where(TrustedContact.user_id == user.id, TrustedContact.email == new_email)):
            raise APIError(409, "duplicate_contact", "This email is already one of your trusted contacts.")
        c.email = new_email
        # a new address must be confirmed again
        c.verification_status, c.verified_at, c.verification_token_hash = "unverified", None, None
        _send_verification(c, user, provider)
    if data.get("name"):
        c.name = data["name"].strip()
    if "relationship" in data:
        c.relationship_label = data["relationship"]
    if data.get("priority") is not None:
        c.priority = data["priority"]
    if data.get("notify_enabled") is not None:
        c.notify_enabled = data["notify_enabled"]
    for flag in ("notify_on_strain", "notify_on_crisis"):
        if data.get(flag) is not None:
            setattr(c, flag, data[flag])
    c.updated_at = utcnow()
    audit(db, user.id, "contact_updated", contact_id=c.id)
    db.commit()
    return contact_out(c)


@router.delete("/{cid}", status_code=204)
def delete_contact(cid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _get(db, user, cid)
    db.delete(c)
    audit(db, user.id, "contact_removed", contact_id=cid)
    db.commit()


@router.post("/{cid}/send-verification")
def resend_verification(cid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db),
                        provider: EmailProvider = Depends(get_email_provider)):
    c = _get(db, user, cid)
    if c.verification_status == "verified":
        raise APIError(409, "already_verified", "This contact has already confirmed.")
    limiter.check(f"verify-send:{c.id}", limit=3, window_seconds=3600)
    _send_verification(c, user, provider)
    db.commit()
    if c.verification_error:
        raise APIError(502, "verification_email_failed", f"Verification email was not sent: {c.verification_error}")
    return contact_out(c)


def _page(title: str, body: str) -> HTMLResponse:
    return HTMLResponse(
        f"<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width'>"
        f"<title>{html.escape(title)}</title></head><body style='font-family:system-ui;background:#0f172a;"
        f"color:#e2e8f0;display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0'>"
        f"<div style='max-width:480px;padding:32px;border:1px solid #22d3ee55;border-radius:16px'>"
        f"<h1 style='color:#22d3ee;font-size:22px'>{html.escape(title)}</h1><p>{html.escape(body)}</p></div></body></html>"
    )


@router.get("/verify/{token}", include_in_schema=False)
def verify(token: str, decline: int = 0, db: Session = Depends(get_db)):
    c = db.scalar(select(TrustedContact).where(TrustedContact.verification_token_hash == sha256_hex(token)))
    if not c:
        return _page("Link not valid", "This confirmation link is invalid or has already been used.")
    owner = db.get(User, c.user_id)
    name = owner.display_name if owner else "the EMORA user"
    c.verification_token_hash = None
    c.updated_at = utcnow()
    if decline:
        c.verification_status = "declined"
        audit(db, c.user_id, "contact_declined", contact_id=c.id)
        db.commit()
        return _page("You declined", f"You will not receive SOS alerts from {name}. Thank you for letting us know.")
    c.verification_status = "verified"
    c.verified_at = utcnow()
    audit(db, c.user_id, "contact_verified", contact_id=c.id)
    db.commit()
    return _page("Thank you", f"You are now a trusted contact for {name}. If they press SOS in EMORA, you will "
                              f"receive an email. EMORA is not an emergency service.")
