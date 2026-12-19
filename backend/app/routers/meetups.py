"""Safe group meetups (meetups-v1).

Safety rules, enforced here:
- Groups only: a meetup needs at least 4 people (host included) to be "confirmed"; never one-to-one.
- Public places in the daytime: starts between 07:00 and 20:00 local time, ends by 22:00, lasts at most 4 hours;
  host and guests confirm it is a public place and that they are 18 or older.
- Verified people: hosts and guests need at least one confirmed trusted contact (used for the "home safe" check).
- The exact venue is shown only to the host and accepted guests; everyone else sees the area.
- Check-in and "I'm home safe": if someone checked in but hasn't marked home safe 2 hours after the end,
  EMORA emails their trusted contacts once.
- Women-only meetups are open to people who confirm they are women (self-declared).
- Any report pauses the meetup until reviewed.
"""

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import APIError, not_found
from app.core.ratelimit import limiter
from app.core.timeutil import as_utc, iso, safe_zone
from app.db import SessionLocal, get_db
from app.deps import get_current_user
from app.models import Meetup, MeetupReport, MeetupRsvp, User, utcnow
from app.services import wellbeing

router = APIRouter(prefix="/api/meetups", tags=["meetups"])
log = logging.getLogger("emora.meetups")

CATEGORIES = ("walk", "study", "sport", "tea", "workshop", "other")
MIN_GROUP = 4
OVERDUE_AFTER = timedelta(hours=2)


class MeetupIn(BaseModel):
    title: str = Field(min_length=4, max_length=80)
    description: str | None = Field(None, max_length=500)
    category: Literal["walk", "study", "sport", "tea", "workshop", "other"]
    area: str = Field(min_length=2, max_length=80)
    venue: str = Field(min_length=3, max_length=120)
    starts_at: datetime
    ends_at: datetime
    max_people: int = Field(10, ge=MIN_GROUP, le=30)
    women_only: bool = False
    public_place: bool
    adult: bool


class RsvpIn(BaseModel):
    adult: bool
    woman: bool = False


class ReportIn(BaseModel):
    reason: str | None = Field(None, max_length=300)


def _has_verified_contact(db: Session, user: User) -> bool:
    return bool(wellbeing.contacts_for(db, user.id, "crisis_manual"))


def _rsvp(db: Session, mid: str, uid: str) -> MeetupRsvp | None:
    return db.scalar(select(MeetupRsvp).where(MeetupRsvp.meetup_id == mid, MeetupRsvp.user_id == uid))


def _accepted(db: Session, mid: str) -> int:
    return db.scalar(select(func.count()).select_from(MeetupRsvp)
                     .where(MeetupRsvp.meetup_id == mid, MeetupRsvp.status == "accepted")) or 0


def _get(db: Session, mid: str) -> Meetup:
    m = db.get(Meetup, mid)
    if not m:
        raise not_found("Meetup")
    return m


def _out(db: Session, m: Meetup, user: User) -> dict:
    is_host = m.host_id == user.id
    r = _rsvp(db, m.id, user.id)
    accepted = _accepted(db, m.id)
    can_see_venue = is_host or (r is not None and r.status == "accepted")
    host = db.get(User, m.host_id)
    out = {
        "id": m.id, "title": m.title, "description": m.description, "category": m.category, "area": m.area,
        "venue": m.venue if can_see_venue else None, "starts_at": iso(m.starts_at), "ends_at": iso(m.ends_at),
        "max_people": m.max_people, "women_only": m.women_only, "status": m.status,
        "people": accepted + 1, "confirmed": accepted + 1 >= MIN_GROUP, "min_people": MIN_GROUP,
        "host": host.display_name if host else "Former member", "is_host": is_host,
        "my_rsvp": None if not r else {"status": r.status, "checked_in": r.checked_in_at is not None,
                                       "home_safe": r.home_safe_at is not None},
    }
    if is_host:
        rows = db.scalars(select(MeetupRsvp).where(MeetupRsvp.meetup_id == m.id)
                          .order_by(MeetupRsvp.created_at)).all()
        out["requests"] = [{"id": x.id, "name": (db.get(User, x.user_id).display_name if db.get(User, x.user_id) else "?"),
                            "status": x.status, "checked_in": x.checked_in_at is not None,
                            "home_safe": x.home_safe_at is not None} for x in rows]
    return out


def _validate_time(body: MeetupIn, user: User) -> None:
    zone = safe_zone(user.timezone)
    start, end = as_utc(body.starts_at), as_utc(body.ends_at)
    ls, le = start.astimezone(zone), end.astimezone(zone)
    if start <= utcnow():
        raise APIError(422, "past_start", "Pick a start time in the future.")
    if end <= start or end - start > timedelta(hours=4):
        raise APIError(422, "bad_duration", "A meetup can last up to 4 hours.")
    if not (7 <= ls.hour < 20) or (le.hour, le.minute) > (22, 0) or le.date() != ls.date():
        raise APIError(422, "not_daytime", "Meetups start between 7 am and 8 pm and end by 10 pm, on the same day.")


@router.get("")
def list_meetups(background: BackgroundTasks, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    check_overdue(db, background=background)
    rows = db.scalars(select(Meetup).where(Meetup.ends_at >= utcnow() - timedelta(hours=6), Meetup.status != "cancelled")
                      .order_by(Meetup.starts_at).limit(50)).all()
    return {"items": [_out(db, m, user) for m in rows if m.status == "open" or m.host_id == user.id],
            "can_join": _has_verified_contact(db, user)}


@router.post("", status_code=201)
def create(body: MeetupIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    limiter.check(f"meetup-create:{user.id}", limit=5, window_seconds=86400)
    if not (body.public_place and body.adult):
        raise APIError(422, "confirm_rules", "Please confirm it's a public place and that you're 18 or older.")
    if not _has_verified_contact(db, user):
        raise APIError(409, "needs_trusted_contact",
                       "Add a trusted contact who has confirmed, so EMORA can check you got home safe.")
    _validate_time(body, user)
    m = Meetup(host_id=user.id, title=body.title.strip(), description=(body.description or "").strip() or None,
               category=body.category, area=body.area.strip(), venue=body.venue.strip(),
               starts_at=as_utc(body.starts_at), ends_at=as_utc(body.ends_at), max_people=body.max_people,
               women_only=body.women_only)
    db.add(m)
    db.flush()
    db.add(MeetupRsvp(meetup_id=m.id, user_id=user.id, status="host"))  # the host also checks in and out
    db.commit()
    return _out(db, m, user)


@router.post("/{mid}/rsvp")
def rsvp(mid: str, body: RsvpIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    m = _get(db, mid)
    if m.status != "open" or as_utc(m.starts_at) <= utcnow():
        raise APIError(409, "closed", "This meetup is not taking requests.")
    if m.host_id == user.id:
        raise APIError(409, "is_host", "You're hosting this meetup.")
    if not body.adult:
        raise APIError(422, "adult_only", "Meetups are for people 18 or older.")
    if m.women_only and not body.woman:
        raise APIError(422, "women_only", "This meetup is for women only.")
    if not _has_verified_contact(db, user):
        raise APIError(409, "needs_trusted_contact",
                       "Add a trusted contact who has confirmed, so EMORA can check you got home safe.")
    if _accepted(db, m.id) + 1 >= m.max_people:
        raise APIError(409, "full", "This meetup is full.")
    r = _rsvp(db, m.id, user.id)
    if r:
        r.status = "requested" if r.status in ("cancelled", "requested") else r.status
    else:
        db.add(MeetupRsvp(meetup_id=m.id, user_id=user.id))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
    return _out(db, m, user)


@router.post("/{mid}/cancel")
def cancel(mid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    m = _get(db, mid)
    if m.host_id == user.id:
        m.status = "cancelled"
    else:
        r = _rsvp(db, m.id, user.id)
        if r:
            r.status = "cancelled"
    db.commit()
    return _out(db, m, user)


@router.post("/{mid}/requests/{rid}/{action}")
def answer(mid: str, rid: str, action: Literal["accept", "decline"], user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    m = _get(db, mid)
    if m.host_id != user.id:
        raise APIError(403, "not_host", "Only the host can do this.")
    r = db.get(MeetupRsvp, rid)
    if not r or r.meetup_id != m.id or r.status == "host":
        raise not_found("Request")
    if action == "accept" and _accepted(db, m.id) + 1 >= m.max_people:
        raise APIError(409, "full", "This meetup is full.")
    r.status = "accepted" if action == "accept" else "declined"
    db.commit()
    return _out(db, m, user)


def _mine(db: Session, m: Meetup, user: User) -> MeetupRsvp:
    r = _rsvp(db, m.id, user.id)
    if not r or r.status not in ("accepted", "host"):
        raise APIError(403, "not_going", "Only the host and accepted guests can do this.")
    return r


@router.post("/{mid}/check-in")
def check_in(mid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    m = _get(db, mid)
    r = _mine(db, m, user)
    now = utcnow()
    if not (as_utc(m.starts_at) - timedelta(hours=1) <= now <= as_utc(m.ends_at) + timedelta(hours=1)):
        raise APIError(409, "not_now", "You can check in from an hour before the meetup until an hour after it ends.")
    r.checked_in_at = r.checked_in_at or now
    db.commit()
    return _out(db, m, user)


@router.post("/{mid}/home-safe")
def home_safe(mid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    m = _get(db, mid)
    r = _mine(db, m, user)
    r.home_safe_at = r.home_safe_at or utcnow()
    db.commit()
    return _out(db, m, user)


@router.post("/{mid}/report")
def report(mid: str, body: ReportIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    m = _get(db, mid)
    db.add(MeetupReport(meetup_id=m.id, reporter_id=user.id, reason=body.reason))
    if m.host_id != user.id:
        m.status = "paused"  # hidden from others until reviewed
    db.commit()
    return {"ok": True}


def check_overdue(db: Session, now: datetime | None = None, background: BackgroundTasks | None = None) -> int:
    """Email trusted contacts of anyone who checked in but hasn't marked home safe 2 hours after the end."""
    now = now or utcnow()
    rows = db.execute(select(MeetupRsvp, Meetup).join(Meetup, Meetup.id == MeetupRsvp.meetup_id).where(
        MeetupRsvp.checked_in_at.is_not(None), MeetupRsvp.home_safe_at.is_(None),
        MeetupRsvp.overdue_alert_at.is_(None), Meetup.ends_at <= now - OVERDUE_AFTER)).all()
    sent = 0
    for r, m in rows:
        user = db.get(User, r.user_id)
        if not user:
            continue
        contacts = wellbeing.contacts_for(db, user.id, "crisis_manual")
        ended = as_utc(m.ends_at).astimezone(safe_zone(user.timezone)).strftime("%I:%M %p").lstrip("0")
        alert = wellbeing._create(db, user, "meetup_overdue", contacts,
                                  {"meetup_id": m.id, "title": m.title, "area": m.area, "ended": ended})
        r.overdue_alert_at = now
        db.commit()
        if background:
            background.add_task(wellbeing.deliver, alert.id)
        else:
            wellbeing.deliver(alert.id)
        sent += 1
    return sent


def _check_in_new_session() -> None:
    db = SessionLocal()
    try:
        check_overdue(db)
    finally:
        db.close()


async def overdue_watcher(every_seconds: int = 300) -> None:
    """Runs inside the app: checks every 5 minutes."""
    while True:
        await asyncio.sleep(every_seconds)
        try:
            await asyncio.to_thread(_check_in_new_session)
        except Exception:  # noqa: BLE001
            log.exception("meetup overdue check failed")
