"""Community: usernames, search, follow requests, close connections, profiles and leaderboards.

Who sees what
  - Anyone signed in: username, name, bio, level and XP, day streak, badges, leaderboard position.
  - Accepted followers: habit trends (water, sleep, exercise, caffeine, steps), each habit only if the owner
    shares it with "followers" (or "close" and the viewer is close).
  - Close friends (mutual: once two people are connected, either can ask, the other accepts): a LIMITED mood
    view, if the owner allows it (main check-in feeling per day, mostly pleasant or difficult), and habits the
    owner shares with "close" only.
  - Never shared with anyone: journal text, chats, live-session results, strain estimates, crisis or SOS data,
    check-in intensity or notes, email address.
"""

import re
from collections import Counter
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import APIError, not_found
from app.core.ratelimit import limiter
from app.core.timeutil import as_utc, safe_zone
from app.db import get_db
from app.deps import get_current_user
from app.models import CheckIn, CloseFriendship, DirectMessage, Follow, User, XPEvent, utcnow
from app.services import gamification as game
from app.services import habits as habit_svc
from app.services.audit import audit
from app.services.insights import valence

router = APIRouter(prefix="/api/social", tags=["social"])

USERNAME_RE = re.compile(r"^[a-z0-9_.]{3,20}$")
RESERVED = {"admin", "emora", "support", "me", "root", "system", "help", "sos", "api"}
Audience = Literal["followers", "close", "private"]


def validate_username(v: str) -> str:
    v = v.strip().lower().lstrip("@")
    if not USERNAME_RE.match(v) or v in RESERVED or v.startswith(".") or v.endswith("."):
        raise ValueError("Use 3-20 letters, numbers, _ or . (not starting or ending with a dot).")
    return v


def username_taken(db: Session, name: str, except_id: str | None = None) -> bool:
    q = select(User.id).where(User.username == name)
    if except_id:
        q = q.where(User.id != except_id)
    return db.scalar(q) is not None


def suggest_username(db: Session, base: str) -> str:
    base = re.sub(r"[^a-z0-9_]", "", base.lower())[:14] or "member"
    if len(base) < 3:
        base = f"{base}_1"
    name, n = base, 1
    while username_taken(db, name) or name in RESERVED:
        n += 1
        name = f"{base}{n}"
    return name


# ------------------------------------------------------------------ helpers
def _notify(user_id: str) -> None:
    """Tell the other person's open pages that their requests or connections changed (live updates)."""
    from app.services.live import broker

    broker.publish(user_id, {"type": "social"})


def _follow(db: Session, follower_id: str, followee_id: str) -> Follow | None:
    return db.scalar(select(Follow).where(Follow.follower_id == follower_id, Follow.followee_id == followee_id))


def _by_username(db: Session, username: str) -> User:
    u = db.scalar(select(User).where(User.username == username.strip().lower().lstrip("@")))
    if not u:
        raise not_found("User")
    return u


def _closeness(db: Session, x: str, y: str) -> CloseFriendship | None:
    a, b = sorted((x, y))
    return db.scalar(select(CloseFriendship).where(CloseFriendship.user_a == a, CloseFriendship.user_b == b))


def connected(db: Session, x: str, y: str) -> bool:
    """Accepted follow in either direction."""
    return db.scalar(select(Follow.id).where(Follow.status == "accepted", or_(
        (Follow.follower_id == x) & (Follow.followee_id == y),
        (Follow.follower_id == y) & (Follow.followee_id == x)))) is not None


def _drop_closeness_if_disconnected(db: Session, x: str, y: str) -> None:
    c = _closeness(db, x, y)
    if c and not connected(db, x, y):
        db.delete(c)


def relationship(db: Session, viewer: User, other: User) -> dict:
    if viewer.id == other.id:
        return {"self": True, "you_follow": "accepted", "follows_you": True, "connected": True, "close": True,
                "close_request": "none", "request_from_them": False}
    out_f = _follow(db, viewer.id, other.id)
    in_f = _follow(db, other.id, viewer.id)
    c = _closeness(db, viewer.id, other.id)
    close_request = "none"
    if c and c.status == "pending":
        close_request = "sent" if c.requested_by == viewer.id else "received"
    return {"self": False, "you_follow": out_f.status if out_f else "none",
            "follows_you": bool(in_f and in_f.status == "accepted"),
            "connected": bool((out_f and out_f.status == "accepted") or (in_f and in_f.status == "accepted")),
            "close": bool(c and c.status == "accepted"), "close_request": close_request,
            "request_from_them": bool(in_f and in_f.status == "pending")}


def card(db: Session, viewer: User, u: User) -> dict:
    lv = game.level_for(game.total_xp(db, u.id))
    return {"username": u.username, "display_name": u.display_name, "bio": u.bio, "level": lv["level"],
            "xp": lv["xp"], "relationship": relationship(db, viewer, u)}


def _week_start(user: User) -> str:
    return (utcnow().astimezone(safe_zone(user.timezone)).date() - timedelta(days=6)).isoformat()


def limited_mood(db: Session, owner: User, days: int = 14) -> dict:
    zone = safe_zone(owner.timezone)
    since = utcnow() - timedelta(days=days)
    rows = db.scalars(select(CheckIn).where(CheckIn.user_id == owner.id, CheckIn.created_at >= since)
                      .order_by(CheckIn.created_at)).all()
    by_day: dict[str, Counter] = {}
    for c in rows:
        d = as_utc(c.created_at).astimezone(zone).date().isoformat()
        by_day.setdefault(d, Counter()).update(c.emotions)
    out = []
    for d, cnt in sorted(by_day.items()):
        vals = Counter(valence(e) for e in cnt.elements())
        p, u = vals.get("pleasant", 0), vals.get("unpleasant", 0)
        tone = "mostly pleasant" if p > u else "mostly difficult" if u > p else "mixed"
        out.append({"date": d, "main_feeling": cnt.most_common(1)[0][0], "tone": tone})
    latest = rows[-1] if rows else None
    return {"days": out,
            "latest": ({"feelings": latest.emotions[:3],
                        "date": as_utc(latest.created_at).astimezone(zone).date().isoformat()} if latest else None),
            "note": "Shared with close friends only: main check-in feeling per day. Journal, chats, sessions "
                    "and anything more detailed are never shared."}


# ------------------------------------------------------------------ me / settings
class ProfileIn(BaseModel):
    username: str | None = None
    bio: str | None = Field(None, max_length=160)
    habit_audience: dict[str, Audience] | None = None
    mood_for_close: bool | None = None
    leaderboard_opt_in: bool | None = None

    @field_validator("username")
    @classmethod
    def _u(cls, v):
        return validate_username(v) if v is not None else v

    @field_validator("habit_audience")
    @classmethod
    def _a(cls, v):
        if v and not set(v) <= set(habit_svc.KINDS):
            raise ValueError("Unknown habit")
        return v


def _me_out(db: Session, user: User) -> dict:
    counts = {
        "followers": db.scalar(select(func.count(Follow.id)).where(Follow.followee_id == user.id,
                                                                    Follow.status == "accepted")) or 0,
        "following": db.scalar(select(func.count(Follow.id)).where(Follow.follower_id == user.id,
                                                                    Follow.status == "accepted")) or 0,
        "requests": db.scalar(select(func.count(Follow.id)).where(Follow.followee_id == user.id,
                                                                   Follow.status == "pending")) or 0,
        "close": db.scalar(select(func.count(CloseFriendship.id)).where(
            CloseFriendship.status == "accepted",
            or_(CloseFriendship.user_a == user.id, CloseFriendship.user_b == user.id))) or 0,
        "unread_messages": db.scalar(select(func.count(DirectMessage.id)).where(
            DirectMessage.recipient_id == user.id, DirectMessage.read_at.is_(None))) or 0,
        "close_requests": db.scalar(select(func.count(CloseFriendship.id)).where(
            CloseFriendship.status == "pending", CloseFriendship.requested_by != user.id,
            or_(CloseFriendship.user_a == user.id, CloseFriendship.user_b == user.id))) or 0,
    }
    return {"username": user.username, "display_name": user.display_name, "bio": user.bio,
            "habit_audience": habit_svc.audience(user), "mood_for_close": user.mood_for_close,
            "leaderboard_opt_in": user.leaderboard_opt_in, "counts": counts, "progress": game.summary(db, user)}


@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not user.username:  # accounts created before usernames existed
        user.username = suggest_username(db, user.email.split("@")[0])
        db.commit()
    return _me_out(db, user)


@router.patch("/me")
def update_me(body: ProfileIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = body.model_dump(exclude_unset=True)
    if data.get("username"):
        if username_taken(db, data["username"], user.id):
            raise APIError(409, "username_taken", "That username is taken. Try another.")
        user.username = data["username"]
    if "bio" in data:
        user.bio = (data["bio"] or "").strip() or None
    if data.get("habit_audience"):
        user.habit_audience = {**habit_svc.audience(user), **data["habit_audience"]}
    for k in ("mood_for_close", "leaderboard_opt_in"):
        if data.get(k) is not None:
            setattr(user, k, data[k])
    audit(db, user.id, "community_settings_updated", fields=sorted(data))
    db.commit()
    return _me_out(db, user)


@router.get("/username-available")
def username_available(name: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        n = validate_username(name)
    except ValueError as exc:
        return {"available": False, "reason": str(exc)}
    return {"available": not username_taken(db, n, user.id), "username": n}


# ------------------------------------------------------------------ search & follow
@router.get("/search")
def search(q: str = Query(..., min_length=1, max_length=40), user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    limiter.check(f"search:{user.id}", limit=60, window_seconds=60)
    term = q.strip().lower().lstrip("@")
    like = f"%{term}%"
    rows = db.scalars(select(User).where(User.username.is_not(None), User.id != user.id,
                                         or_(User.username.like(f"{term}%"), func.lower(User.display_name).like(like)))
                      .order_by(User.username).limit(20)).all()
    rows.sort(key=lambda u: (u.username != term, not u.username.startswith(term), u.username))
    return {"items": [card(db, user, u) for u in rows]}


@router.post("/follow/{username}", status_code=201)
def follow(username: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    limiter.check(f"follow:{user.id}", limit=40, window_seconds=3600)
    other = _by_username(db, username)
    if other.id == user.id:
        raise APIError(422, "self_follow", "You can't follow yourself.")
    f = _follow(db, user.id, other.id)
    # Follow back: they already follow you and you accepted them, so no second request is needed.
    reverse = _follow(db, other.id, user.id)
    follow_back = reverse is not None and reverse.status == "accepted"
    if not f:
        f = Follow(follower_id=user.id, followee_id=other.id)
        if follow_back:
            f.status, f.accepted_at = "accepted", utcnow()
        db.add(f)
        audit(db, user.id, "followed_back" if follow_back else "follow_requested", target=other.id)
        db.commit()
    elif f.status == "pending" and follow_back:
        f.status, f.accepted_at = "accepted", utcnow()
        audit(db, user.id, "followed_back", target=other.id)
        db.commit()
    _notify(other.id)
    return card(db, user, other)


@router.delete("/follow/{username}")
def unfollow(username: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    other = _by_username(db, username)
    f = _follow(db, user.id, other.id)
    if f:
        db.delete(f)
        db.flush()
        _drop_closeness_if_disconnected(db, user.id, other.id)
        db.commit()
    return card(db, user, other)


@router.get("/requests")
def requests(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Follow).where(Follow.followee_id == user.id, Follow.status == "pending")
                      .order_by(Follow.created_at.desc())).all()
    return {"items": [{"id": f.id, **card(db, user, db.get(User, f.follower_id)), "requested_at": f.created_at.isoformat()}
                      for f in rows]}


@router.post("/requests/{fid}/{action}")
def answer_request(fid: str, action: Literal["accept", "decline"], user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    f = db.get(Follow, fid)
    if not f or f.followee_id != user.id or f.status != "pending":
        raise not_found("Request")
    other = db.get(User, f.follower_id)
    if action == "accept":
        f.status, f.accepted_at = "accepted", utcnow()
        db.flush()
        game.evaluate_badges(db, user)
        game.evaluate_badges(db, other)
    else:
        db.delete(f)
    audit(db, user.id, f"follow_{action}ed", follower=other.id)
    db.commit()
    _notify(other.id)
    return card(db, user, other)


@router.get("/followers")
def followers(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Follow).where(Follow.followee_id == user.id, Follow.status == "accepted")
                      .order_by(Follow.accepted_at.desc())).all()
    return {"items": [card(db, user, db.get(User, f.follower_id)) for f in rows]}


@router.get("/following")
def following(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Follow).where(Follow.follower_id == user.id).order_by(Follow.created_at.desc())).all()
    return {"items": [{**card(db, user, db.get(User, f.followee_id)), "status": f.status} for f in rows]}


# ------------------------------------------------------------------ close friends (mutual)
@router.get("/close")
def close_friends(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(CloseFriendship).where(
        or_(CloseFriendship.user_a == user.id, CloseFriendship.user_b == user.id))
        .order_by(CloseFriendship.created_at.desc())).all()
    out = {"friends": [], "incoming": [], "outgoing": []}
    for c in rows:
        other = db.get(User, c.user_b if c.user_a == user.id else c.user_a)
        bucket = "friends" if c.status == "accepted" else "outgoing" if c.requested_by == user.id else "incoming"
        out[bucket].append(card(db, user, other))
    return out


@router.post("/close/{username}", status_code=201)
def request_close(username: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Ask a connection to be close friends. If they already asked you, this accepts."""
    limiter.check(f"close:{user.id}", limit=40, window_seconds=3600)
    other = _by_username(db, username)
    if other.id == user.id:
        raise APIError(422, "self_close", "You can't be your own close friend.")
    if not connected(db, user.id, other.id):
        raise APIError(409, "not_connected", "You can only ask people you're connected with (one of you follows the other).")
    c = _closeness(db, user.id, other.id)
    if not c:
        a, b = sorted((user.id, other.id))
        db.add(CloseFriendship(user_a=a, user_b=b, requested_by=user.id))
        audit(db, user.id, "close_requested", other=other.id)
    elif c.status == "pending" and c.requested_by != user.id:
        c.status, c.accepted_at = "accepted", utcnow()
        audit(db, user.id, "close_accepted", other=other.id)
    db.commit()
    _notify(other.id)
    return card(db, user, other)


@router.post("/close/{username}/accept")
def accept_close(username: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    other = _by_username(db, username)
    c = _closeness(db, user.id, other.id)
    if not c or c.status != "pending" or c.requested_by == user.id:
        raise not_found("Close friend request")
    c.status, c.accepted_at = "accepted", utcnow()
    audit(db, user.id, "close_accepted", other=other.id)
    db.commit()
    _notify(other.id)
    return card(db, user, other)


@router.delete("/close/{username}")
def end_close(username: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Decline, cancel, or end a close friendship. Either person can do this at any time."""
    other = _by_username(db, username)
    c = _closeness(db, user.id, other.id)
    if c:
        db.delete(c)
        audit(db, user.id, "close_ended", other=other.id)
        db.commit()
    return card(db, user, other)


@router.delete("/followers/{username}")
def remove_follower(username: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    other = _by_username(db, username)
    f = _follow(db, other.id, user.id)
    if f:
        db.delete(f)
        db.flush()
        _drop_closeness_if_disconnected(db, user.id, other.id)
        db.commit()
    return {"removed": bool(f)}


# ------------------------------------------------------------------ profile
@router.get("/users/{username}")
def profile(username: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    owner = _by_username(db, username)
    rel = relationship(db, user, owner)
    is_self = rel["self"]
    follower = is_self or rel["you_follow"] == "accepted"
    close = is_self or rel["close"]
    prog = game.summary(db, owner)
    out = {**card(db, user, owner), "xp_week": prog["xp_week"], "level_info": {k: prog[k] for k in (
        "level", "xp", "level_start", "next_level_at", "progress")},
        "streak": prog["streak"], "badges": prog["badges"], "hidden": {}}
    aud = habit_svc.audience(owner)
    if follower:
        visible = [k for k, a in aud.items() if is_self or a == "followers" or (a == "close" and close)]
        out["habits"] = habit_svc.series(db, owner, 30, visible) if visible else None
        if len(visible) < len(aud):
            out["hidden"]["some_habits"] = "Some habits are private or shared only with close friends."
    else:
        out["habits"] = None
        out["hidden"]["habits"] = "Follow and be accepted to see habit trends."
    if close and (is_self or owner.mood_for_close):
        out["mood"] = limited_mood(db, owner)
    else:
        out["mood"] = None
        out["hidden"]["mood"] = ("Only close friends can see a limited mood view." if owner.mood_for_close
                                 else f"{owner.display_name} doesn't share mood.")
    return out


# ------------------------------------------------------------------ leaderboard
@router.get("/leaderboard")
def leaderboard(scope: Literal["following", "everyone"] = "following", period: Literal["week", "all"] = "week",
                user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if scope == "following":  # friends: people you follow and people who follow you (accepted)
        ids = set(db.scalars(select(Follow.followee_id).where(Follow.follower_id == user.id,
                                                             Follow.status == "accepted")))
        ids |= set(db.scalars(select(Follow.follower_id).where(Follow.followee_id == user.id,
                                                              Follow.status == "accepted")))
        ids.add(user.id)
        people = db.scalars(select(User).where(User.id.in_(ids))).all()
    else:
        people = db.scalars(select(User).where(User.username.is_not(None),
                                               or_(User.leaderboard_opt_in.is_(True), User.id == user.id))).all()
    since = _week_start(user) if period == "week" else None
    xp_q = select(XPEvent.user_id, func.coalesce(func.sum(XPEvent.amount), 0)).where(
        XPEvent.user_id.in_([p.id for p in people]))
    if since:
        xp_q = xp_q.where(XPEvent.day >= since)
    xp = dict(db.execute(xp_q.group_by(XPEvent.user_id)).all())
    rows = sorted(people, key=lambda p: (-int(xp.get(p.id, 0)), p.username or ""))[:100]
    items = []
    for i, p in enumerate(rows):
        items.append({"rank": i + 1, "username": p.username, "display_name": p.display_name,
                      "xp": int(xp.get(p.id, 0)), "level": game.level_for(game.total_xp(db, p.id))["level"],
                      "is_you": p.id == user.id})
    return {"scope": scope, "period": period, "items": items,
            "note": "XP comes from check-ins, journaling, exercises and healthy habit goals, capped at 150 a day. "
                    "Mood never affects XP."}
