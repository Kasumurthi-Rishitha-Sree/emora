"""Writing and behaviour signals (signals-v1): gentle, explainable patterns compared with the person's own past.

Each signal compares the last 7 days with the 21 days before (the person's own baseline) and is reported only
when the change is clear and there is enough data. None of this is a diagnosis, nothing here alerts anyone, and
the person sees exactly what each line is based on.

Signals
- Absolutist words in journal entries ("always", "never", "nothing", "completely"...): research links a higher
  rate to low mood and anxiety (Al-Mosaiwi & Johnstone, Clinical Psychological Science, 2018).
- First-person singular words ("I", "me", "my"): a higher rate is associated with low mood (Rude et al., 2004).
- Fewer check-ins than usual (pulling back is a common early sign).
- Less sleep than usual (from habit logs).
- Late-night activity (check-ins, journal or chat between 00:00 and 04:00).
"""

from __future__ import annotations

import re
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.timeutil import as_utc, safe_zone
from app.models import ChatMessage, CheckIn, HabitLog, JournalEntry, User, utcnow

SIGNALS_VERSION = "signals-v1"
ABSOLUTIST = {"always", "never", "nothing", "completely", "totally", "entire", "everyone", "nobody", "everything",
              "constantly", "definitely", "absolutely", "whole", "all", "every", "must", "forever"}
FIRST_PERSON = {"i", "me", "my", "myself", "mine"}
WORD = re.compile(r"[a-z']+")
MIN_WORDS = 150
DISCLAIMER = ("Patterns from your own entries and logs, compared with your previous three weeks. "
              "They are prompts to reflect, not a diagnosis.")


def _rates(texts: list[str]) -> tuple[int, float, float]:
    words = [w for t in texts for w in WORD.findall((t or "").lower())]
    n = len(words)
    if not n:
        return 0, 0.0, 0.0
    return n, sum(w in ABSOLUTIST for w in words) / n, sum(w in FIRST_PERSON for w in words) / n


def compute(db: Session, user: User) -> dict:
    now = utcnow()
    week, base = now - timedelta(days=7), now - timedelta(days=28)
    zone = safe_zone(user.timezone)
    out: list[dict] = []

    entries = db.scalars(select(JournalEntry).where(JournalEntry.user_id == user.id, JournalEntry.created_at >= base)).all()
    recent = [e.content for e in entries if as_utc(e.created_at) >= week]
    before = [e.content for e in entries if as_utc(e.created_at) < week]
    n1, abs1, fp1 = _rates(recent)
    n0, abs0, fp0 = _rates(before)
    if n1 >= MIN_WORDS and n0 >= MIN_WORDS:
        if abs1 >= 1.5 * abs0 and abs1 - abs0 >= 0.005:
            out.append({"key": "absolutist", "title": "More all-or-nothing words",
                        "detail": f"Words like \u201calways\u201d, \u201cnever\u201d and \u201cnothing\u201d made up "
                                  f"{abs1:.1%} of your journal words this week, against {abs0:.1%} before. "
                                  "Thinking in extremes often comes with a heavy week.",
                        "basis": "journal"})
        if fp1 >= 1.3 * fp0 and fp1 - fp0 >= 0.01:
            out.append({"key": "first_person", "title": "Turning inward",
                        "detail": f"\u201cI\u201d, \u201cme\u201d and \u201cmy\u201d made up {fp1:.1%} of your words "
                                  f"this week, against {fp0:.1%} before. When we struggle, our attention often turns "
                                  "inward; reaching out to someone can help.",
                        "basis": "journal"})

    cis = db.scalars(select(CheckIn).where(CheckIn.user_id == user.id, CheckIn.created_at >= base)).all()
    c1 = sum(1 for c in cis if as_utc(c.created_at) >= week)
    c0 = (len(cis) - c1) / 3  # weekly average over the 3 weeks before
    if c0 >= 3 and c1 <= c0 / 2:
        out.append({"key": "fewer_checkins", "title": "Fewer check-ins",
                    "detail": f"{c1} check-ins this week, against about {round(c0)} a week before. "
                              "Pulling back is common when things feel heavy.", "basis": "check-ins"})

    sleep = db.scalars(select(HabitLog).where(HabitLog.user_id == user.id, HabitLog.kind == "sleep",
                                              HabitLog.created_at >= base)).all()
    by_day: dict[str, float] = {}
    for s in sleep:
        by_day[s.day] = by_day.get(s.day, 0.0) + s.value
    cut = (now - timedelta(days=7)).astimezone(zone).date().isoformat()
    s1 = [v for d, v in by_day.items() if d >= cut]
    s0 = [v for d, v in by_day.items() if d < cut]
    if len(s1) >= 3 and len(s0) >= 5:
        a1, a0 = sum(s1) / len(s1), sum(s0) / len(s0)
        if a0 - a1 >= 1.0:
            out.append({"key": "less_sleep", "title": "Less sleep than usual",
                        "detail": f"About {a1:.1f} hours a night this week, against {a0:.1f} before.",
                        "basis": "habits"})

    times = [c.created_at for c in cis if as_utc(c.created_at) >= week]
    times += [e.created_at for e in entries if as_utc(e.created_at) >= week]
    times += db.scalars(select(ChatMessage.created_at).where(ChatMessage.user_id == user.id, ChatMessage.role == "user",
                                                             ChatMessage.created_at >= week)).all()
    late = sum(1 for t in times if as_utc(t).astimezone(zone).hour < 4)
    if late >= 3 and late >= 0.3 * len(times):
        out.append({"key": "late_nights", "title": "Late nights",
                    "detail": f"{late} of your {len(times)} entries and messages this week were between midnight and "
                              "4 am.", "basis": "activity times"})
    return {"version": SIGNALS_VERSION, "items": out, "disclaimer": DISCLAIMER}
