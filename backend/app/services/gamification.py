"""XP, levels, streaks and badges.

Designed to reward consistency and healthy habits, never extremes or how someone feels:
  - XP comes from doing things (checking in, journaling, exercises, live sessions, habits in proportion to
    your goals). Too much caffeine or too little sleep takes a little away (at most 15 XP a day).
    Mood, emotions, strain and crisis messages never earn or cost XP.
  - Every source has its own daily limit and the total is capped at 150 XP a day, so grinding does not pay.
  - Awards are idempotent (a ledger with unique keys); habit-goal XP is recomputed when logs change.
"""

from __future__ import annotations

import logging
import math
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.timeutil import as_utc, safe_zone
from app.models import (
    AssessmentSession, CheckIn, Follow, InterventionInteraction, JournalEntry, User, UserBadge, XPEvent,
    utcnow,
)
from app.services import habits as habit_svc

log = logging.getLogger("emora.xp")

DAILY_CAP = 150
RULES = {  # source: (xp per event, max events per day)
    "checkin": (10, 1),
    "journal": (15, 2),
    "wellness": (10, 3),
    "session": (15, 2),
    "habit_log": (5, 1),
    "reach_out": (10, 3),  # a message sent to a real person or a courage-ladder step
    "streak": (0, 1),  # amount computed: 2 x current check-in streak, up to 20
}
HABIT_GOAL_XP = {"water": 10, "sleep": 10, "exercise": 10, "caffeine": 5, "steps": 10}  # full marks per habit
HABIT_PENALTY_FLOOR = -15  # the most habits can take away in one day


def habit_xp(totals: dict, g: dict) -> dict[str, dict]:
    """XP per habit for one day, in proportion to how far you got, with gentle penalties for too much
    caffeine and too little sleep. Returns {kind: {"xp": int, "why": str}} for logged habits."""
    out: dict[str, dict] = {}
    for kind, goal_key in (("water", "water"), ("exercise", "exercise"), ("steps", "steps")):
        if kind in totals:
            v = min(totals[kind], habit_svc.EXERCISE_COUNT_CAP) if kind == "exercise" else totals[kind]
            frac = min(v / g[goal_key], 1.0)
            out[kind] = {"xp": round(HABIT_GOAL_XP[kind] * frac), "why": f"{round(frac * 100)}% of your goal"}
    if "sleep" in totals:
        h = totals["sleep"]
        if g["sleep_min"] <= h <= g["sleep_max"]:
            out["sleep"] = {"xp": 10, "why": "7-9 hours, well rested"}
        elif 6 <= h < g["sleep_min"]:
            out["sleep"] = {"xp": 5, "why": "a little under 7 hours"}
        elif g["sleep_max"] < h <= 10:
            out["sleep"] = {"xp": 5, "why": "a little over 9 hours"}
        elif 5 <= h < 6 or h > 10:
            out["sleep"] = {"xp": 0, "why": "outside the healthy range"}
        else:
            out["sleep"] = {"xp": -5, "why": "under 5 hours of sleep"}
    if "caffeine" in totals:
        mg = totals["caffeine"]
        if mg <= g["caffeine_limit"]:
            out["caffeine"] = {"xp": 5, "why": f"within the {g['caffeine_limit']} mg limit"}
        elif mg <= 600:
            out["caffeine"] = {"xp": -5, "why": f"over the {g['caffeine_limit']} mg limit"}
        else:
            out["caffeine"] = {"xp": -10, "why": "well over the caffeine limit"}
    return out


# ------------------------------------------------------------------ levels
def level_for(xp: int) -> dict:
    """Level n starts at 50*n*(n-1) XP: 0, 100, 300, 600, 1000, 1500, ..."""
    n = int((1 + math.sqrt(1 + 8 * max(xp, 0) / 100)) / 2)
    start, nxt = 50 * n * (n - 1), 50 * (n + 1) * n
    return {"level": n, "xp": xp, "level_start": start, "next_level_at": nxt,
            "progress": round((xp - start) / (nxt - start), 3)}


def total_xp(db: Session, user_id: str, since_day: str | None = None) -> int:
    q = select(func.coalesce(func.sum(XPEvent.amount), 0)).where(XPEvent.user_id == user_id)
    if since_day:
        q = q.where(XPEvent.day >= since_day)
    return int(db.scalar(q) or 0)


def _today(user: User) -> date:
    return utcnow().astimezone(safe_zone(user.timezone)).date()


def _local_day(user: User, dt) -> str:
    return as_utc(dt).astimezone(safe_zone(user.timezone)).date().isoformat()


# ------------------------------------------------------------------ awarding
def _award(db: Session, user: User, key: str, source: str, amount: int, day: str) -> int:
    if amount <= 0 or db.scalar(select(XPEvent.id).where(XPEvent.user_id == user.id, XPEvent.key == key)):
        return 0
    used = int(db.scalar(select(func.coalesce(func.sum(XPEvent.amount), 0))
                         .where(XPEvent.user_id == user.id, XPEvent.day == day, XPEvent.amount > 0)) or 0)
    amount = min(amount, DAILY_CAP - used)  # penalties never raise the cap
    if amount <= 0:
        return 0
    db.add(XPEvent(user_id=user.id, key=key, source=source, amount=amount, day=day))
    db.flush()
    return amount


def _count_today(db: Session, user: User, source: str, day: str) -> int:
    return int(db.scalar(select(func.count(XPEvent.id)).where(
        XPEvent.user_id == user.id, XPEvent.source == source, XPEvent.day == day)) or 0)


def award_event(db: Session, user: User, source: str, ref: str, when=None) -> int:
    """Award XP for an activity (checkin/journal/wellness/session/habit_log). Returns XP gained (with streak bonus)."""
    try:
        day = _local_day(user, when) if when else _today(user).isoformat()
        amount, per_day = RULES[source]
        if _count_today(db, user, source, day) >= per_day:
            return 0
        key = f"{source}:{day}" if per_day == 1 else f"{source}:{ref}"
        gained = _award(db, user, key, source, amount, day)
        if source == "checkin" and gained:
            streak = streaks(db, user)["current"]
            gained += _award(db, user, f"streak:{day}", "streak", min(2 * streak, 20), day)
        evaluate_badges(db, user)
        return gained
    except Exception:  # noqa: BLE001 - XP must never break the action that earned it
        log.exception("xp award failed")
        return 0


def recompute_habit_day(db: Session, user: User, day: str) -> int:
    """Make habit XP for one day match the logs. Returns the change (can be negative)."""
    try:
        totals = habit_svc.daily_totals(db, user.id, date.fromisoformat(day)).get(day, {})
        rows = db.scalars(select(XPEvent).where(XPEvent.user_id == user.id, XPEvent.day == day,
                                                XPEvent.source.in_(("habit_goal", "habit_penalty", "habit_log")))).all()
        before = sum(r.amount for r in rows)
        for r in rows:
            db.delete(r)
        db.flush()
        parts = habit_xp(totals, habit_svc.goals(user))
        penalty = max(sum(p["xp"] for p in parts.values() if p["xp"] < 0), HABIT_PENALTY_FLOOR)
        if totals:
            _award(db, user, f"habit_log:{day}", "habit_log", RULES["habit_log"][0], day)
        for kind, p in parts.items():
            if p["xp"] > 0:
                _award(db, user, f"habit:{kind}:{day}", "habit_goal", p["xp"], day)
        if penalty < 0:
            db.add(XPEvent(user_id=user.id, key=f"habit_penalty:{day}", source="habit_penalty", amount=penalty, day=day))
        db.flush()
        after = int(db.scalar(select(func.coalesce(func.sum(XPEvent.amount), 0)).where(
            XPEvent.user_id == user.id, XPEvent.day == day,
            XPEvent.source.in_(("habit_goal", "habit_penalty", "habit_log")))) or 0)
        evaluate_badges(db, user)
        return after - before
    except Exception:  # noqa: BLE001
        log.exception("habit xp recompute failed")
        return 0


# ------------------------------------------------------------------ streaks
def _run(days: set[date], today: date) -> tuple[int, int]:
    """(current, best). Current counts back from today, or from yesterday if today is not done yet."""
    best = run = 0
    prev = None
    for d in sorted(days):
        run = run + 1 if prev and (d - prev).days == 1 else 1
        best = max(best, run)
        prev = d
    start = today if today in days else today - timedelta(days=1)
    cur = 0
    while start - timedelta(days=cur) in days:
        cur += 1
    return cur, best


def streaks(db: Session, user: User) -> dict:
    """One day streak: a day counts when you did anything healthy in EMORA (check-in, journal, exercise,
    habit log or live session), i.e. any day with XP. Current runs back from today, or from yesterday
    while today is still open."""
    today = _today(user)
    days = {date.fromisoformat(d) for d in db.scalars(
        select(XPEvent.day).where(XPEvent.user_id == user.id).distinct())}
    cur, best = _run(days, today)
    return {"current": cur, "best": best, "done_today": today in days}


# ------------------------------------------------------------------ badges
BADGES = {
    "first_checkin": {"title": "First step", "description": "Your first check-in", "icon": "sprout"},
    "streak_7": {"title": "One week strong", "description": "A 7-day streak", "icon": "flame"},
    "streak_30": {"title": "Habit of a month", "description": "A 30-day streak", "icon": "crown"},
    "hydrated_7": {"title": "Hydration hero", "description": "Reached your water goal on 7 days", "icon": "droplet"},
    "sleep_7": {"title": "Well rested", "description": "7 nights of 7-9 hours sleep", "icon": "moon"},
    "active_10": {"title": "On the move", "description": "Reached your exercise goal on 10 days", "icon": "activity"},
    "steps_7": {"title": "Step it up", "description": "Reached your step goal on 7 days", "icon": "footprints"},
    "caffeine_7": {"title": "Balanced boost", "description": "7 days within the caffeine limit", "icon": "coffee"},
    "mindful_10": {"title": "Mindful ten", "description": "Completed 10 wellness exercises", "icon": "leaf"},
    "journal_10": {"title": "Storyteller", "description": "Saved 10 journal entries", "icon": "book"},
    "session_5": {"title": "Self-aware", "description": "Saved 5 live sessions", "icon": "brain"},
    "level_5": {"title": "Level 5", "description": "Reached level 5", "icon": "star"},
    "level_10": {"title": "Level 10", "description": "Reached level 10", "icon": "trophy"},
    "connector": {"title": "Connector", "description": "Made your first connection", "icon": "users"},
}


def _goal_days(db: Session, user: User, kind: str) -> int:
    g = habit_svc.goals(user)
    return sum(1 for kinds in habit_svc.daily_totals(db, user.id).values()
               if habit_svc.met(kind, kinds.get(kind), g, kind in kinds))


def evaluate_badges(db: Session, user: User) -> list[str]:
    have = set(db.scalars(select(UserBadge.badge).where(UserBadge.user_id == user.id)))
    st = None
    new: list[str] = []

    def check(badge: str, cond) -> None:
        if badge not in have and cond():
            db.add(UserBadge(user_id=user.id, badge=badge))
            new.append(badge)

    def best_checkin() -> int:
        nonlocal st
        st = st or streaks(db, user)
        return st["best"]

    count = lambda model, *conds: int(db.scalar(select(func.count(model.id)).where(*conds)) or 0)  # noqa: E731
    check("first_checkin", lambda: count(CheckIn, CheckIn.user_id == user.id) >= 1)
    check("streak_7", lambda: best_checkin() >= 7)
    check("streak_30", lambda: best_checkin() >= 30)
    check("hydrated_7", lambda: _goal_days(db, user, "water") >= 7)
    check("sleep_7", lambda: _goal_days(db, user, "sleep") >= 7)
    check("active_10", lambda: _goal_days(db, user, "exercise") >= 10)
    check("steps_7", lambda: _goal_days(db, user, "steps") >= 7)
    check("caffeine_7", lambda: _goal_days(db, user, "caffeine") >= 7)
    check("mindful_10", lambda: count(InterventionInteraction, InterventionInteraction.user_id == user.id,
                                      InterventionInteraction.action == "completed") >= 10)
    check("journal_10", lambda: count(JournalEntry, JournalEntry.user_id == user.id,
                                      JournalEntry.status == "saved") >= 10)
    check("session_5", lambda: count(AssessmentSession, AssessmentSession.user_id == user.id,
                                     AssessmentSession.status == "completed") >= 5)
    lvl = level_for(total_xp(db, user.id))["level"]
    check("level_5", lambda: lvl >= 5)
    check("level_10", lambda: lvl >= 10)
    check("connector", lambda: count(Follow, Follow.status == "accepted",
                                     (Follow.follower_id == user.id) | (Follow.followee_id == user.id)) >= 1)
    if new:
        db.flush()
    return new


def badges_out(db: Session, user_id: str) -> list[dict]:
    rows = db.scalars(select(UserBadge).where(UserBadge.user_id == user_id).order_by(UserBadge.earned_at)).all()
    return [{"id": b.badge, **BADGES.get(b.badge, {"title": b.badge, "description": "", "icon": "star"}),
             "earned_at": b.earned_at.isoformat()} for b in rows]


def summary(db: Session, user: User) -> dict:
    today = _today(user)
    week_start = (today - timedelta(days=6)).isoformat()
    xp = total_xp(db, user.id)
    return {**level_for(xp), "xp_week": total_xp(db, user.id, week_start),
            "xp_today": total_xp(db, user.id, today.isoformat()), "daily_cap": DAILY_CAP,
            "streak": streaks(db, user), "badges": badges_out(db, user.id),
            "all_badges": [{"id": k, **v} for k, v in BADGES.items()]}
