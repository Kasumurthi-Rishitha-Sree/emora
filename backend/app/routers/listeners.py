"""Peer listeners (listeners-v1): trained student volunteers, ranked by the people they actually helped.

- Becoming a listener needs a short safety training (all 5 answers right). Listeners are not counsellors.
- Only the person who talked to a listener can rate that conversation, once: "Did you feel heard?",
  "Were they kind?" (1-5) and "Would you talk to them again?".
- Score = weighted average of (heard + kind) / 2, where a rating counts half as much every 60 days.
  Levels: Listener (trained) -> Trusted Listener (5+ ratings, score >= 4.0) -> Mentor (20+ ratings, score >= 4.5).
  There is no public leaderboard.
- One report pauses a listener until reviewed, whatever their score.
- Seekers' messages are crisis-screened: they see Tele-MANAS and 112 at once, their trusted contacts get the usual
  automatic alert, and the listener sees a hand-over note.
"""

from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import APIError, not_found
from app.core.ratelimit import limiter
from app.core.timeutil import as_utc, iso
from app.db import get_db
from app.deps import get_current_user
from app.models import ListenerChat, ListenerMessage, ListenerProfile, ListenerRating, ListenerReport, User, utcnow
from app.services import wellbeing
from app.services.live import broker
from app.services.safety import safety_payload, screen

router = APIRouter(prefix="/api/listeners", tags=["listeners"])

HALF_LIFE_DAYS = 60
QUIZ = [
    {"q": "Someone says they want to end their life. What do you do first?",
     "options": ["Change the topic to cheer them up", "Stay calm, take it seriously, and share Tele-MANAS 14416 or 112",
                 "Tell them they are overreacting"], "answer": 1},
    {"q": "What is your role as a peer listener?",
     "options": ["Diagnose what is wrong", "Listen without judging and help them feel heard", "Give medicine advice"],
     "answer": 1},
    {"q": "A person shares something private. You...",
     "options": ["Keep it between you, unless someone is in danger", "Share it with friends to get advice",
                 "Post about it anonymously"], "answer": 0},
    {"q": "Which reply is the most supportive?",
     "options": ["\"Others have it worse.\"", "\"That sounds really hard. Do you want to tell me more?\"",
                 "\"Just think positive.\""], "answer": 1},
    {"q": "You feel out of your depth in a conversation. You...",
     "options": ["Pretend you know what to do", "Say so kindly and point them to Tele-MANAS or a counsellor",
                 "Stop replying"], "answer": 1},
]
HANDOVER = ("This person may be at risk. Stay calm and kind, tell them they matter, and ask them to call Tele-MANAS "
            "(14416) or 112 now. You are not expected to handle this alone; EMORA has shown them these resources.")


class BecomeIn(BaseModel):
    languages: list[Literal["en", "te", "hi"]] = Field(min_length=1, max_length=3)
    topics: list[str] = Field(default_factory=list, max_length=6)
    bio: str | None = Field(None, max_length=200)


class QuizIn(BaseModel):
    answers: list[int] = Field(min_length=len(QUIZ), max_length=len(QUIZ))


class ChatIn(BaseModel):
    listener: str = Field(min_length=1, max_length=24)
    topic: str | None = Field(None, max_length=24)


class MessageIn(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


class RateIn(BaseModel):
    heard: int = Field(ge=1, le=5)
    kind: int = Field(ge=1, le=5)
    again: bool


class ReportIn(BaseModel):
    reason: str | None = Field(None, max_length=300)


def standing(db: Session, listener_id: str, trained: bool) -> dict:
    now = utcnow()
    rows = db.scalars(select(ListenerRating).where(ListenerRating.listener_id == listener_id)).all()
    wsum = 0.0
    total = 0.0
    for r in rows:
        age = max(0.0, (now - as_utc(r.created_at)).total_seconds() / 86400)
        w = 0.5 ** (age / HALF_LIFE_DAYS)
        wsum += w
        total += w * (r.heard + r.kind) / 2
    score = round(total / wsum, 2) if wsum else None
    n = len(rows)
    level = None
    if trained:
        level = "listener"
        if score is not None and n >= 20 and score >= 4.5:
            level = "mentor"
        elif score is not None and n >= 5 and score >= 4.0:
            level = "trusted"
    again = round(100 * sum(1 for r in rows if r.again) / n) if n else None
    return {"level": level, "score": score, "ratings": n, "would_talk_again_pct": again}


def _profile(db: Session, user_id: str) -> ListenerProfile | None:
    return db.scalar(select(ListenerProfile).where(ListenerProfile.user_id == user_id))


def _profile_out(db: Session, p: ListenerProfile | None) -> dict | None:
    if not p:
        return None
    return {"status": p.status, "languages": p.languages or [], "topics": p.topics or [], "bio": p.bio,
            "paused_reason": p.paused_reason, **standing(db, p.user_id, p.status != "training")}


@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"profile": _profile_out(db, _profile(db, user.id)),
            "quiz": [{"q": q["q"], "options": q["options"]} for q in QUIZ]}


@router.post("/me")
def become(body: BecomeIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _profile(db, user.id)
    if not p:
        p = ListenerProfile(user_id=user.id)
        db.add(p)
    p.languages, p.topics, p.bio = list(body.languages), body.topics, (body.bio or "").strip() or None
    db.commit()
    return _profile_out(db, p)


@router.post("/me/training")
def training(body: QuizIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _profile(db, user.id)
    if not p:
        raise APIError(409, "no_profile", "Tell us your languages first.")
    wrong = [i + 1 for i, (a, q) in enumerate(zip(body.answers, QUIZ)) if a != q["answer"]]
    if wrong:
        return {"passed": False, "wrong": wrong, "profile": _profile_out(db, p)}
    if p.status == "training":
        p.status, p.trained_at = "active", utcnow()
        db.commit()
    return {"passed": True, "wrong": [], "profile": _profile_out(db, p)}


@router.post("/me/pause")
def pause(paused: bool = Query(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _profile(db, user.id)
    if not p or p.status == "training":
        raise APIError(409, "not_listener", "Finish the training first.")
    if not paused and p.paused_reason:
        raise APIError(409, "under_review", "Your listener profile is paused while a report is reviewed.")
    p.status = "paused" if paused else "active"
    db.commit()
    return _profile_out(db, p)


@router.get("")
def find(language: str | None = Query(None, max_length=5), user: User = Depends(get_current_user),
         db: Session = Depends(get_db)):
    rows = db.scalars(select(ListenerProfile).where(ListenerProfile.status == "active",
                                                    ListenerProfile.user_id != user.id)).all()
    out = []
    order = {"mentor": 0, "trusted": 1, "listener": 2}
    for p in rows:
        if language and language not in (p.languages or []):
            continue
        u = db.get(User, p.user_id)
        if not u or not u.username:
            continue
        out.append({"username": u.username, "display_name": u.display_name, "bio": p.bio, "languages": p.languages,
                    "topics": p.topics, "online": broker.online(u.id), **standing(db, p.user_id, True)})
    out.sort(key=lambda x: (not x["online"], order.get(x["level"] or "listener", 3), -(x["score"] or 0)))
    return {"items": out[:30]}


def _chat(db: Session, cid: str, user: User) -> ListenerChat:
    c = db.get(ListenerChat, cid)
    if not c or user.id not in (c.seeker_id, c.listener_id):
        raise not_found("Conversation")
    return c


def _chat_out(db: Session, c: ListenerChat, user: User) -> dict:
    other = db.get(User, c.listener_id if user.id == c.seeker_id else c.seeker_id)
    rated = db.scalar(select(ListenerRating.id).where(ListenerRating.chat_id == c.id)) is not None
    return {"id": c.id, "status": c.status, "topic": c.topic, "created_at": iso(c.created_at),
            "role": "seeker" if user.id == c.seeker_id else "listener",
            "with": {"username": other.username if other else None,
                     "display_name": (other.display_name if other else "Former member")},
            "rated": rated}


@router.post("/chats", status_code=201)
def start_chat(body: ChatIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    limiter.check(f"listener-chat:{user.id}", limit=10, window_seconds=3600)
    lu = db.scalar(select(User).where(User.username == body.listener))
    p = _profile(db, lu.id) if lu else None
    if not lu or not p or p.status != "active" or lu.id == user.id:
        raise APIError(409, "listener_unavailable", "This listener isn't available right now.")
    c = ListenerChat(seeker_id=user.id, listener_id=lu.id, topic=body.topic)
    db.add(c)
    db.commit()
    broker.publish(lu.id, {"type": "listener", "chat": c.id})
    return _chat_out(db, c, user)


@router.get("/chats")
def my_chats(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(ListenerChat).where(or_(ListenerChat.seeker_id == user.id,
                                                     ListenerChat.listener_id == user.id))
                      .order_by(ListenerChat.created_at.desc()).limit(30)).all()
    return {"items": [_chat_out(db, c, user) for c in rows]}


@router.get("/chats/{cid}")
def read_chat(cid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _chat(db, cid, user)
    msgs = db.scalars(select(ListenerMessage).where(ListenerMessage.chat_id == c.id)
                      .order_by(ListenerMessage.created_at)).all()
    risky = any(m.safety_flag and m.sender_id == c.seeker_id for m in msgs)
    return {"chat": _chat_out(db, c, user),
            "items": [{"id": m.id, "body": m.body, "mine": m.sender_id == user.id, "created_at": iso(m.created_at)}
                      for m in msgs],
            "handover": HANDOVER if (risky and user.id == c.listener_id) else None}


@router.post("/chats/{cid}/messages", status_code=201)
def send(cid: str, body: MessageIn, background: BackgroundTasks, user: User = Depends(get_current_user),
         db: Session = Depends(get_db)):
    c = _chat(db, cid, user)
    if c.status != "open":
        raise APIError(409, "chat_ended", "This conversation has ended.")
    limiter.check(f"listener-msg:{user.id}", limit=60, window_seconds=600)
    text = body.body.strip()
    flag = screen(text) if user.id == c.seeker_id else None
    m = ListenerMessage(chat_id=c.id, sender_id=user.id, body=text, safety_flag=flag)
    db.add(m)
    db.commit()
    alert = None
    if flag:
        a = wellbeing.maybe_crisis_auto(db, user, flag, "listener_chat")
        if a:
            background.add_task(wellbeing.deliver, a.id)
            alert = wellbeing.alert_out(a)
    broker.publish(c.listener_id if user.id == c.seeker_id else c.seeker_id, {"type": "listener", "chat": c.id})
    return {"id": m.id, "safety": safety_payload(flag), "crisis_alert": alert}


@router.post("/chats/{cid}/end")
def end(cid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _chat(db, cid, user)
    if c.status == "open":
        c.status, c.ended_at = "ended", utcnow()
        db.commit()
        broker.publish(c.listener_id if user.id == c.seeker_id else c.seeker_id, {"type": "listener", "chat": c.id})
    return _chat_out(db, c, user)


@router.post("/chats/{cid}/rate")
def rate(cid: str, body: RateIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _chat(db, cid, user)
    if user.id != c.seeker_id:
        raise APIError(403, "only_seeker", "Only the person who talked to the listener can rate.")
    has_listener_reply = db.scalar(select(ListenerMessage.id).where(ListenerMessage.chat_id == c.id,
                                                                    ListenerMessage.sender_id == c.listener_id))
    if not has_listener_reply:
        raise APIError(409, "no_conversation", "You can rate after the listener has replied.")
    db.add(ListenerRating(chat_id=c.id, listener_id=c.listener_id, heard=body.heard, kind=body.kind, again=body.again))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise APIError(409, "already_rated", "You already rated this conversation.")
    return {"ok": True}


@router.post("/chats/{cid}/report")
def report(cid: str, body: ReportIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _chat(db, cid, user)
    db.add(ListenerReport(chat_id=c.id, reporter_id=user.id, reason=body.reason))
    if user.id == c.seeker_id:  # a report pauses the listener until reviewed
        p = _profile(db, c.listener_id)
        if p:
            p.status, p.paused_reason = "paused", "A report is being reviewed."
    c.status, c.ended_at = "ended", c.ended_at or utcnow()
    db.commit()
    return {"ok": True}


