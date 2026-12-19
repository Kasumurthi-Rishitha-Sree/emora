"""Reach out (reach-out-v1): help people take small steps towards the humans around them.

- "Help me say it": short message drafts the person edits and sends themselves. EMORA never sends
  these messages; it only helps with the words. Drafts come from Gemini; if it is busy, from fixed
  templates that are labelled as such.
- Courage ladder: five small steps, from replying to a friend to meeting in person. Self-reported.
- Reconnect nudges: trusted contacts the person has not reached out to for 14 days.
- Weekly count: how many times this week the person reached out to someone. This is EMORA's main
  success measure, not time spent with the AI.
"""

from __future__ import annotations

from datetime import timedelta

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ConnectionAction, TrustedContact, User, utcnow

REACH_OUT_VERSION = "reach-out-v1"
NUDGE_AFTER = timedelta(days=14)
WEEK = timedelta(days=7)

LADDER = [
    {"step": 1, "title": "Reply to someone", "detail": "Answer a message or react to something a friend shared."},
    {"step": 2, "title": "Send a check-in", "detail": "Message someone \u201cthinking of you, how are you?\u201d"},
    {"step": 3, "title": "Share how you feel", "detail": "Tell one person honestly how you have been. \u201cHelp me say it\u201d can draft it."},
    {"step": 4, "title": "Hear a voice", "detail": "Send a voice note or make a short call."},
    {"step": 5, "title": "Meet in person", "detail": "Have tea, take a walk or study together."},
]

TONES = ("gentle", "direct", "light")


class DraftSet(BaseModel):
    drafts: list[str] = Field(min_length=1, max_length=3)


SYSTEM = (
    "You help a person write a short message to someone they know, to reconnect or to say how they feel. "
    "Write in the person's own voice (first person), warm and natural, like a real text message: 1 to 3 short "
    "sentences, no hashtags, no emojis unless the tone is light, no therapy words, no mention of any app or AI. "
    "Never invent facts about either person. If a language is given, write the messages in that language. "
    "Return JSON: {\"drafts\": [three different versions]}."
)


def draft_prompt(person: str | None, relationship: str | None, situation: str | None, tone: str,
                 language: str | None) -> str:
    who = person or "a friend"
    rel = f" ({relationship})" if relationship else ""
    lines = [f"Recipient: {who}{rel}.", f"Tone: {tone}."]
    if situation:
        lines.append(f"What I want to say or what is going on (in my words): {situation[:600]}")
    else:
        lines.append("I have not talked to them in a while and want to reconnect.")
    if language:
        lines.append(f"Language: {language}.")
    return "\n".join(lines)


def template_drafts(person: str | None, situation: str | None) -> list[str]:
    name = person or "there"
    if situation:
        return [
            f"Hey {name}, I've been having a hard time lately and I'd really like to talk. Are you free sometime this week?",
            f"Hi {name}, can I be honest? Things have felt heavy for me recently. Could we catch up soon?",
            f"{name}, I miss talking to you. I've had a lot on my mind and would love to hear your voice. Call later?",
        ]
    return [
        f"Hey {name}, I was just thinking about you. How have you been?",
        f"Hi {name}! It's been a while. Want to catch up this week?",
        f"{name}, random message, but I miss our talks. How's everything going?",
    ]


def _actions_since(db: Session, user_id: str, since) -> list[ConnectionAction]:
    return list(db.scalars(select(ConnectionAction).where(ConnectionAction.user_id == user_id,
                                                          ConnectionAction.created_at >= since)
                           .order_by(ConnectionAction.created_at.desc())).all())


def summary(db: Session, user: User) -> dict:
    now = utcnow()
    week = _actions_since(db, user.id, now - WEEK)
    all_ladder = db.scalars(select(ConnectionAction.step).where(ConnectionAction.user_id == user.id,
                                                                ConnectionAction.kind == "ladder")).all()
    done_steps = sorted({s for s in all_ladder if s})
    ladder = [{**s, "done": s["step"] in done_steps} for s in LADDER]
    next_step = next((s["step"] for s in ladder if not s["done"]), None)

    recent = _actions_since(db, user.id, now - NUDGE_AFTER)
    reached = {(a.person or "").strip().lower() for a in recent if a.person}
    contacts = db.scalars(select(TrustedContact).where(TrustedContact.user_id == user.id)
                          .order_by(TrustedContact.priority)).all()
    nudges = [{"name": c.name, "relationship": c.relationship_label,
               "message": f"You haven't reached out to {c.name} in a while. Say hi?"}
              for c in contacts if c.name.strip().lower() not in reached][:3]
    people = sorted({a.person for a in week if a.person})
    return {
        "version": REACH_OUT_VERSION,
        "week": {"count": len(week), "people": people},
        "ladder": ladder, "next_step": next_step,
        "nudges": nudges,
        "contacts": [{"name": c.name, "relationship": c.relationship_label} for c in contacts],
    }
