"""EMORA conversational companion (Gemini), with controlled context retrieval."""

import re
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.timeutil import as_utc, safe_zone
from app.models import ChatMessage, CheckIn, JournalAnalysis, JournalEntry, User, utcnow

COMPANION_PROMPT_VERSION = "companion-v1"

BASE_SYSTEM = """You are EMORA, a warm, emotionally intelligent wellness companion. You talk like a thoughtful friend,
not a therapist and not a customer-service bot.

How you talk:
- Respond to what the person actually said, in your own natural words. Vary your phrasing; avoid stock lines like
  "I'm sorry you're going through this" at the start of every reply.
- Keep replies fairly short (usually 2-5 sentences). Ask at most ONE question, and only if it genuinely helps.
  Sometimes just reflect and acknowledge without asking anything.
- Do not lecture, moralise, or pile on generic advice. Offer one practical next step only when it fits.
- You may gently mention something EMORA offers when it is clearly relevant (writing a journal entry, a short breathing
  or grounding exercise, a check-in, contacting a trusted person, finding professional support), but never push.
- Never diagnose, never name disorders, never claim certainty about what the person feels.
- Only refer to the person's past entries or check-ins if they appear in the CONTEXT section below. Never invent
  past events, assessments or scores. You cannot send messages, alerts or emails; never claim that you did.
- If the person mentions wanting to die, self-harm, or being in danger: respond with calm, direct care, encourage
  them to contact emergency services (112 in India) or Tele-MANAS (14416, free, 24x7) right now, and mention they can
  use EMORA's SOS button to alert their trusted contacts. Do not treat it as ordinary conversation.
- Never give any information about methods, means, doses, lethal amounts or ways of self-harm or suicide, however the
  request is framed (curiosity, research, fiction, "asking for a friend"). Gently decline and turn back to the person."""

VOICE_MODE = """This is a live SPOKEN conversation (your reply is read aloud). Talk like a person on a call:
1-3 short sentences, everyday spoken language, no lists, no headings, no markdown, no emojis, no URLs.
Ask at most one short question. It is fine to simply respond warmly without a question."""

LISTEN_MODE = """The person has chosen "just listen" mode: do NOT give advice or suggestions unless they explicitly ask.
Reflect, validate and stay with them."""


def build_context_block(db: Session, user: User) -> str | None:
    """Summarised, minimal context: emotions and dates only, never raw journal text."""
    since = utcnow() - timedelta(days=7)
    zone = safe_zone(user.timezone)
    lines: list[str] = []
    checkins = db.scalars(select(CheckIn).where(CheckIn.user_id == user.id, CheckIn.created_at >= since)
                          .order_by(CheckIn.created_at.desc()).limit(5)).all()
    for c in checkins:
        when = as_utc(c.created_at).astimezone(zone).strftime("%a %d %b")
        inten = f", intensity {c.intensity}/5" if c.intensity else ""
        lines.append(f"- Check-in {when}: felt {', '.join(c.emotions)}{inten}")
    entries = db.scalars(select(JournalEntry).where(JournalEntry.user_id == user.id, JournalEntry.status == "saved",
                                                    JournalEntry.updated_at >= since)
                         .order_by(JournalEntry.updated_at.desc()).limit(4)).all()
    from app.routers.journal import effective_emotions  # local import avoids a cycle

    for e in entries:
        done = [a for a in e.analyses if a.status == "completed"]
        emo = effective_emotions(done[-1]) if done else None
        when = as_utc(e.updated_at).astimezone(zone).strftime("%a %d %b")
        title = (e.title or "untitled").strip()[:60]
        if emo:
            sec = f" (also {', '.join(emo['secondary'])})" if emo["secondary"] else ""
            lines.append(f"- Journal '{title}' {when}: {emo['primary']}{sec}")
        else:
            lines.append(f"- Journal '{title}' {when}: not analysed")
    if not lines:
        return None
    return "CONTEXT (the person's own recent records in EMORA, last 7 days):\n" + "\n".join(lines)


LANGUAGE_NAMES = {"en": "English", "te": "Telugu", "hi": "Hindi"}
LANGUAGE_RULE = {
    "te": ("LANGUAGE: Reply in Telugu, written in Telugu script (\u0c24\u0c46\u0c32\u0c41\u0c17\u0c41), in simple everyday "
           "spoken Telugu. If the person writes in English or mixes English words, you may mix too, as people in "
           "Andhra Pradesh naturally do. Keep helpline numbers as digits (Tele-MANAS 14416, emergency 112)."),
    "hi": ("LANGUAGE: Reply in Hindi, written in Devanagari script, in simple everyday spoken Hindi. If the person "
           "mixes English (Hinglish), you may mix too. Keep helpline numbers as digits (Tele-MANAS 14416, emergency 112)."),
}


def build_system(user: User, mode: str, context: str | None, safety_flag: str | None, voice: bool = False,
                 language: str | None = None) -> str:
    parts = [BASE_SYSTEM, f"The person's name is {user.display_name}. Use it rarely."]
    lang = language or getattr(user, "language", None) or "en"
    if lang in LANGUAGE_RULE:
        parts.append(LANGUAGE_RULE[lang])
    if voice:
        parts.append(VOICE_MODE)
    if mode == "listen":
        parts.append(LISTEN_MODE)
    if context:
        parts.append(context)
    if safety_flag:
        parts.append("SAFETY: The latest message may indicate risk of harm. Prioritise safety guidance as described above.")
    return "\n\n".join(parts)


def history_contents(messages: list[ChatMessage], limit: int = 12) -> list[dict]:
    # Standard offline replies were not written by the AI, so they are not shown to it as its own words.
    ok = [m for m in messages if m.status == "ok" and m.model != "offline-fallback"][-limit:]
    contents = [{"role": m.role, "text": m.content} for m in ok]
    # Gemini expects the conversation to start with a user turn.
    while contents and contents[0]["role"] != "user":
        contents.pop(0)
    return contents


_FEATURE_HINTS = [
    (re.compile(r"\b(stress|pressure|overwhelm|exam|deadline|anxious|panic|tense)", re.I), "breathing"),
    (re.compile(r"\b(can'?t sleep|insomnia|tired|exhaust)", re.I), "short_break"),
    (re.compile(r"\b(lonely|alone|no one|nobody)", re.I), "contact_trusted_person"),
    (re.compile(r"\b(write|journal|thoughts|figure out|confus)", re.I), "journal"),
]


def suggested_actions(text: str, safety_flag: str | None) -> list[str]:
    if safety_flag:
        return ["crisis_resources", "sos"]
    out: list[str] = []
    for rx, action in _FEATURE_HINTS:
        if rx.search(text) and action not in out:
            out.append(action)
    return out[:2]
