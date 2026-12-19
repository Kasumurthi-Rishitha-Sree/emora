"""Circles (circles-v1): small moderated groups by language, college or topic.

- At most 8 people per circle; members appear under a random friendly alias until they choose to show their name.
- The person who creates a circle is its moderator; moderators can hide posts and remove members.
- Every post is crisis-screened. A post asking about methods is never shown to others; any crisis post shows
  the writer Tele-MANAS (14416) and 112, and sends the usual automatic alert to their trusted contacts.
- A post reported by 2 members is hidden until a moderator looks at it.
"""

import random
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import APIError, not_found
from app.core.ratelimit import limiter
from app.core.timeutil import iso
from app.db import get_db
from app.deps import get_current_user
from app.models import Circle, CircleMember, CirclePost, CircleReport, User
from app.services import wellbeing
from app.services.live import broker
from app.services.safety import safety_payload, screen

router = APIRouter(prefix="/api/circles", tags=["circles"])

TOPICS = {
    "exam_stress": "Exam stress", "homesickness": "Missing home", "first_job": "First job", "loneliness": "Feeling lonely",
    "sleep": "Sleep", "general": "Just talk",
}
PROMPTS = {
    "exam_stress": "What is one small thing that helped you study this week?",
    "homesickness": "What do you miss most about home, and what has made this place feel a little more like it?",
    "first_job": "What surprised you most at work this week?",
    "loneliness": "When did you last feel connected to someone, even for a moment?",
    "sleep": "What does your evening look like in the hour before bed?",
    "general": "What is one good thing and one hard thing from your week?",
}
ADJ = ["Quiet", "Gentle", "Brave", "Calm", "Kind", "Bright", "Steady", "Warm", "Hopeful", "Patient"]
ANIMALS = ["Owl", "Deer", "Sparrow", "Otter", "Panda", "Koel", "Dolphin", "Robin", "Fox", "Peacock"]
REPORTS_TO_HIDE = 2


class CircleIn(BaseModel):
    name: str = Field(min_length=3, max_length=60)
    topic: Literal["exam_stress", "homesickness", "first_job", "loneliness", "sleep", "general"]
    language: Literal["en", "te", "hi"] = "en"
    description: str | None = Field(None, max_length=300)


class PostIn(BaseModel):
    body: str = Field(min_length=1, max_length=1000)


class ReportIn(BaseModel):
    reason: str | None = Field(None, max_length=200)


def _member(db: Session, circle_id: str, user_id: str) -> CircleMember | None:
    return db.scalar(select(CircleMember).where(CircleMember.circle_id == circle_id, CircleMember.user_id == user_id))


def _count(db: Session, circle_id: str) -> int:
    return db.scalar(select(func.count()).select_from(CircleMember).where(CircleMember.circle_id == circle_id)) or 0


def _alias(db: Session, circle_id: str) -> str:
    taken = set(db.scalars(select(CircleMember.alias).where(CircleMember.circle_id == circle_id)).all())
    for _ in range(50):
        a = f"{random.choice(ADJ)} {random.choice(ANIMALS)}"
        if a not in taken:
            return a
    return f"Friend {len(taken) + 1}"


def _circle_out(db: Session, c: Circle, me: CircleMember | None) -> dict:
    return {"id": c.id, "name": c.name, "topic": c.topic, "topic_label": TOPICS.get(c.topic, c.topic),
            "language": c.language, "description": c.description, "members": _count(db, c.id),
            "max_members": c.max_members, "prompt": PROMPTS.get(c.topic),
            "joined": me is not None, "role": me.role if me else None, "alias": me.alias if me else None,
            "show_name": me.show_name if me else False}


def _get(db: Session, cid: str) -> Circle:
    c = db.get(Circle, cid)
    if not c:
        raise not_found("Circle")
    return c


def _require_member(db: Session, c: Circle, user: User) -> CircleMember:
    m = _member(db, c.id, user.id)
    if not m:
        raise APIError(403, "not_a_member", "Join this circle first.")
    return m


def _notify(db: Session, c: Circle, except_id: str) -> None:
    for uid in db.scalars(select(CircleMember.user_id).where(CircleMember.circle_id == c.id)).all():
        if uid != except_id:
            broker.publish(uid, {"type": "circle", "circle": c.id})


@router.get("")
def list_circles(language: str | None = Query(None, max_length=5), topic: str | None = Query(None, max_length=24),
                 user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(Circle).order_by(Circle.created_at.desc()).limit(100)
    if language:
        q = q.where(Circle.language == language)
    if topic:
        q = q.where(Circle.topic == topic)
    rows = db.scalars(q).all()
    mine = {m.circle_id: m for m in db.scalars(select(CircleMember).where(CircleMember.user_id == user.id)).all()}
    items = [_circle_out(db, c, mine.get(c.id)) for c in rows]
    items.sort(key=lambda i: (not i["joined"], i["members"] >= i["max_members"]))
    return {"items": items, "topics": TOPICS}


@router.post("", status_code=201)
def create(body: CircleIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    limiter.check(f"circle-create:{user.id}", limit=5, window_seconds=86400)
    c = Circle(name=body.name.strip(), topic=body.topic, language=body.language,
               description=(body.description or "").strip() or None, created_by=user.id)
    db.add(c)
    db.flush()
    m = CircleMember(circle_id=c.id, user_id=user.id, role="moderator", alias=_alias(db, c.id))
    db.add(m)
    db.commit()
    return _circle_out(db, c, m)


@router.post("/{cid}/join")
def join(cid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _get(db, cid)
    m = _member(db, c.id, user.id)
    if not m:
        if _count(db, c.id) >= c.max_members:
            raise APIError(409, "circle_full", "This circle is full. Try another, or start your own.")
        m = CircleMember(circle_id=c.id, user_id=user.id, alias=_alias(db, c.id))
        db.add(m)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            m = _member(db, c.id, user.id)
    return _circle_out(db, c, m)


@router.post("/{cid}/leave")
def leave(cid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _get(db, cid)
    m = _require_member(db, c, user)
    db.delete(m)
    db.flush()
    if m.role == "moderator":  # hand moderation to the longest-standing member
        nxt = db.scalar(select(CircleMember).where(CircleMember.circle_id == c.id).order_by(CircleMember.joined_at))
        if nxt:
            nxt.role = "moderator"
    db.commit()
    return {"ok": True}


@router.patch("/{cid}/me")
def show_name(cid: str, show: bool = Query(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _get(db, cid)
    m = _require_member(db, c, user)
    m.show_name = show
    db.commit()
    return _circle_out(db, c, m)


@router.get("/{cid}/posts")
def posts(cid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _get(db, cid)
    me = _require_member(db, c, user)
    members = {m.user_id: m for m in db.scalars(select(CircleMember).where(CircleMember.circle_id == c.id)).all()}
    rows = db.scalars(select(CirclePost).where(CirclePost.circle_id == c.id)
                      .order_by(CirclePost.created_at.desc()).limit(100)).all()
    out = []
    for p in reversed(rows):
        mine = p.user_id == user.id
        if p.status != "visible" and not (mine or me.role == "moderator"):
            continue
        m = members.get(p.user_id)
        author = None
        if m:
            u = db.get(User, p.user_id)
            author = u.display_name if (m.show_name and u) else m.alias
        out.append({"id": p.id, "body": p.body, "author": author or "Former member", "mine": mine,
                    "status": p.status, "created_at": iso(p.created_at),
                    "reports": db.scalar(select(func.count()).select_from(CircleReport)
                                         .where(CircleReport.post_id == p.id)) if me.role == "moderator" else None})
    return {"circle": _circle_out(db, c, me), "items": out}


@router.post("/{cid}/posts", status_code=201)
def write(cid: str, body: PostIn, background: BackgroundTasks, user: User = Depends(get_current_user),
          db: Session = Depends(get_db)):
    c = _get(db, cid)
    _require_member(db, c, user)
    limiter.check(f"circle-post:{user.id}", limit=30, window_seconds=600)
    text = body.body.strip()
    flag = screen(text)
    p = CirclePost(circle_id=c.id, user_id=user.id, body=text, safety_flag=flag,
                   status="hidden" if flag == "method_request" else "visible")
    db.add(p)
    db.commit()
    alert = None
    if flag:
        a = wellbeing.maybe_crisis_auto(db, user, flag, "circle")
        if a:
            background.add_task(wellbeing.deliver, a.id)
            alert = wellbeing.alert_out(a)
    if p.status == "visible":
        _notify(db, c, user.id)
    return {"id": p.id, "status": p.status, "safety": safety_payload(flag), "crisis_alert": alert}


@router.post("/{cid}/posts/{pid}/report")
def report(cid: str, pid: str, body: ReportIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _get(db, cid)
    _require_member(db, c, user)
    p = db.get(CirclePost, pid)
    if not p or p.circle_id != c.id:
        raise not_found("Post")
    db.add(CircleReport(post_id=p.id, reporter_id=user.id, reason=body.reason))
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        return {"ok": True, "status": p.status}
    n = db.scalar(select(func.count()).select_from(CircleReport).where(CircleReport.post_id == p.id)) or 0
    if n >= REPORTS_TO_HIDE:
        p.status = "hidden"
    db.commit()
    return {"ok": True, "status": p.status}


@router.post("/{cid}/posts/{pid}/{action}")
def moderate(cid: str, pid: str, action: Literal["hide", "show"], user: User = Depends(get_current_user),
             db: Session = Depends(get_db)):
    c = _get(db, cid)
    if _require_member(db, c, user).role != "moderator":
        raise APIError(403, "not_moderator", "Only the circle's moderator can do this.")
    p = db.get(CirclePost, pid)
    if not p or p.circle_id != c.id:
        raise not_found("Post")
    if action == "show" and p.safety_flag == "method_request":
        raise APIError(409, "unsafe_post", "This post can't be shown because it asks about ways to self-harm.")
    p.status = "hidden" if action == "hide" else "visible"
    db.commit()
    return {"ok": True, "status": p.status}


@router.delete("/{cid}/members/{alias}")
def remove_member(cid: str, alias: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _get(db, cid)
    if _require_member(db, c, user).role != "moderator":
        raise APIError(403, "not_moderator", "Only the circle's moderator can do this.")
    m = db.scalar(select(CircleMember).where(CircleMember.circle_id == c.id, CircleMember.alias == alias))
    if not m or m.user_id == user.id:
        raise not_found("Member")
    db.delete(m)
    db.commit()
    return {"ok": True}
