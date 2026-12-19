"""Direct messages between close friends.

- Only people who are close friends (both accepted) can send messages. If the close friendship ends, the
  history stays readable for both but nobody can send.
- Messages are stored on the EMORA server, not end-to-end encrypted; the UI says so.
- Crisis language: the sender sees helplines at once, and the recipient sees a gentle note with the message
  ("your friend may be going through a hard time") plus helplines. No automatic emails from chats between friends.
"""

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import APIError
from app.core.ratelimit import limiter
from app.core.timeutil import iso
from app.db import get_db
from app.deps import get_current_user
from app.models import CloseFriendship, DirectMessage, User, utcnow
from app.routers.social import _by_username, _closeness
from app.services.safety import CRISIS_FLAGS, safety_payload, screen

router = APIRouter(prefix="/api/messages", tags=["messages"])
PAGE = 50


def _is_close(db: Session, a: str, b: str) -> bool:
    c = _closeness(db, a, b)
    return bool(c and c.status == "accepted")


def _msg_out(m: DirectMessage, me: str) -> dict:
    flag = screen(m.body)
    return {"id": m.id, "mine": m.sender_id == me, "body": m.body, "created_at": iso(m.created_at),
            "read": m.read_at is not None,
            "concern": (flag in CRISIS_FLAGS) and m.sender_id != me}


def _pair(a: str, b: str):
    return or_(and_(DirectMessage.sender_id == a, DirectMessage.recipient_id == b),
               and_(DirectMessage.sender_id == b, DirectMessage.recipient_id == a))


@router.get("")
def conversations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Your close friends (you can message them) plus anyone you have past messages with."""
    friend_ids = set()
    for c in db.scalars(select(CloseFriendship).where(CloseFriendship.status == "accepted", or_(
            CloseFriendship.user_a == user.id, CloseFriendship.user_b == user.id))):
        friend_ids.add(c.user_b if c.user_a == user.id else c.user_a)
    partners = set(db.scalars(select(DirectMessage.recipient_id).where(DirectMessage.sender_id == user.id))) | \
        set(db.scalars(select(DirectMessage.sender_id).where(DirectMessage.recipient_id == user.id)))
    items = []
    for uid in friend_ids | partners:
        other = db.get(User, uid)
        if not other:
            continue
        last = db.scalar(select(DirectMessage).where(_pair(user.id, uid)).order_by(DirectMessage.created_at.desc()).limit(1))
        unread = db.scalar(select(func.count(DirectMessage.id)).where(
            DirectMessage.sender_id == uid, DirectMessage.recipient_id == user.id, DirectMessage.read_at.is_(None))) or 0
        items.append({"username": other.username, "display_name": other.display_name, "can_message": uid in friend_ids,
                      "unread": unread, "last": _msg_out(last, user.id) if last else None,
                      "_sort": last.created_at.isoformat() if last else ""})
    items.sort(key=lambda i: (i["_sort"], i["display_name"]), reverse=True)
    for i in items:
        i.pop("_sort")
    return {"items": items, "unread_total": sum(i["unread"] for i in items),
            "note": "Messages are stored on the EMORA server. They are not end-to-end encrypted."}


@router.get("/unread")
def unread(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.scalar(select(func.count(DirectMessage.id)).where(DirectMessage.recipient_id == user.id,
                                                            DirectMessage.read_at.is_(None))) or 0
    return {"unread": n}


@router.get("/{username}")
def thread(username: str, before: str | None = Query(None), user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    other = _by_username(db, username)
    q = select(DirectMessage).where(_pair(user.id, other.id))
    if before:
        q = q.where(DirectMessage.created_at < datetime.fromisoformat(before.replace("Z", "+00:00")))
    rows = list(reversed(db.scalars(q.order_by(DirectMessage.created_at.desc()).limit(PAGE)).all()))
    now = utcnow()
    for m in rows:
        if m.recipient_id == user.id and m.read_at is None:
            m.read_at = now
    db.commit()
    concern = any(_msg_out(m, user.id)["concern"] for m in rows[-10:])
    return {"with": {"username": other.username, "display_name": other.display_name},
            "can_message": _is_close(db, user.id, other.id), "items": [_msg_out(m, user.id) for m in rows],
            "has_more": len(rows) == PAGE,
            "support": safety_payload("self_harm") if concern else None}


class MessageIn(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


@router.post("/{username}", status_code=201)
def send(username: str, body: MessageIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    limiter.check(f"dm:{user.id}", limit=60, window_seconds=60)
    other = _by_username(db, username)
    if other.id == user.id:
        raise APIError(422, "self_message", "You can't message yourself.")
    if not _is_close(db, user.id, other.id):
        raise APIError(403, "not_close_friends", "You can message only your close friends.")
    text = body.body.strip()
    if not text:
        raise APIError(422, "empty", "Write a message first.")
    m = DirectMessage(sender_id=user.id, recipient_id=other.id, body=text)
    db.add(m)
    db.commit()
    from app.services.live import broker

    broker.publish(other.id, {"type": "message", "from": user.username})
    flag = screen(text)
    return {"message": _msg_out(m, user.id), "safety": safety_payload(flag) if flag else None}
