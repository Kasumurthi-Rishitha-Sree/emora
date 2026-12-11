"""Daily habits: water, sleep, exercise, caffeine, steps.

Goals are deliberately in healthy ranges, so the XP built on them never rewards extremes:
  - water: reach your daily goal (default 2,000 ml; adjustable 1,000-4,000 ml)
  - sleep: 7-9 hours (more or less earns nothing)
  - exercise: at least 30 minutes; amounts above 120 minutes a day count as 120
  - caffeine: stay at or under 400 mg a day (the FDA's general guidance for healthy adults)
  - steps: reach your daily goal (default 7,000)
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.timeutil import safe_zone
from app.models import HabitLog, User, utcnow

KINDS = {
    "water": {"label": "Water", "unit": "ml", "max_log": 2000, "day_cap": 6000},
    "sleep": {"label": "Sleep", "unit": "hours", "max_log": 14, "day_cap": 16},
    "exercise": {"label": "Exercise", "unit": "minutes", "max_log": 300, "day_cap": 600},
    "caffeine": {"label": "Caffeine", "unit": "mg", "max_log": 600, "day_cap": 2000},
    "steps": {"label": "Steps", "unit": "steps", "max_log": 60000, "day_cap": 100000},
}
DEFAULT_GOALS = {"water": 2000, "exercise": 30, "steps": 7000}
GOAL_LIMITS = {"water": (1000, 4000), "exercise": (10, 120), "steps": (2000, 20000)}
SLEEP_RANGE = (7.0, 9.0)
CAFFEINE_LIMIT = 400
EXERCISE_COUNT_CAP = 120
CAFFEINE_PRESETS = {"coffee": 95, "tea": 47, "espresso": 63, "energy drink": 80, "none today": 0}
DEFAULT_AUDIENCE = {k: "followers" for k in KINDS}


def goals(user: User) -> dict:
    g = dict(DEFAULT_GOALS)
    for k, v in (user.habit_goals or {}).items():
        if k in GOAL_LIMITS:
            lo, hi = GOAL_LIMITS[k]
            g[k] = max(lo, min(hi, v))
    return {**g, "sleep_min": SLEEP_RANGE[0], "sleep_max": SLEEP_RANGE[1], "caffeine_limit": CAFFEINE_LIMIT}


def audience(user: User) -> dict:
    return {**DEFAULT_AUDIENCE, **(user.habit_audience or {})}


def local_today(user: User) -> date:
    return utcnow().astimezone(safe_zone(user.timezone)).date()


def daily_totals(db: Session, user_id: str, since: date | None = None) -> dict[str, dict[str, float]]:
    """{day: {kind: total}} with per-day caps applied."""
    q = select(HabitLog).where(HabitLog.user_id == user_id)
    if since:
        q = q.where(HabitLog.day >= since.isoformat())
    out: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for r in db.scalars(q):
        out[r.day][r.kind] += r.value
    return {d: {k: min(v, KINDS[k]["day_cap"]) for k, v in kinds.items()} for d, kinds in out.items()}


def met(kind: str, total: float | None, g: dict, logged: bool) -> bool:
    if total is None:
        return False
    if kind == "water":
        return total >= g["water"]
    if kind == "sleep":
        return g["sleep_min"] <= total <= g["sleep_max"]
    if kind == "exercise":
        return min(total, EXERCISE_COUNT_CAP) >= g["exercise"]
    if kind == "caffeine":
        return logged and total <= g["caffeine_limit"]
    if kind == "steps":
        return total >= g["steps"]
    return False


def series(db: Session, user: User, days: int, kinds: list[str] | None = None) -> dict:
    today = local_today(user)
    start = today - timedelta(days=days - 1)
    totals = daily_totals(db, user.id, start)
    g = goals(user)
    kinds = kinds or list(KINDS)
    out = {}
    for k in kinds:
        pts = []
        for i in range(days):
            d = (start + timedelta(days=i)).isoformat()
            v = totals.get(d, {}).get(k)
            pts.append({"date": d, "value": round(v, 1) if v is not None else None,
                        "met": met(k, v, g, v is not None)})
        out[k] = {**KINDS[k], "points": pts, "days_met": sum(p["met"] for p in pts)}
    return {"days": days, "goals": g, "habits": out}


def today_summary(db: Session, user: User) -> dict:
    today = local_today(user).isoformat()
    totals = daily_totals(db, user.id, local_today(user)).get(today, {})
    g = goals(user)
    logs = db.scalars(select(HabitLog).where(HabitLog.user_id == user.id, HabitLog.day == today)
                      .order_by(HabitLog.created_at.desc())).all()
    return {
        "day": today, "goals": g,
        "totals": {k: round(totals.get(k, 0), 1) for k in KINDS},
        "logged": {k: k in totals for k in KINDS},
        "met": {k: met(k, totals.get(k), g, k in totals) for k in KINDS},
        "logs": [{"id": r.id, "kind": r.kind, "value": r.value, "label": r.label,
                  "at": r.created_at.isoformat()} for r in logs],
        "caffeine_presets": CAFFEINE_PRESETS,
    }


def parse_day(user: User, value: str | None) -> str:
    today = local_today(user)
    if not value:
        return today.isoformat()
    d = datetime.strptime(value, "%Y-%m-%d").date()
    if d > today or d < today - timedelta(days=7):
        raise ValueError("You can log for today or up to 7 days back.")
    return d.isoformat()
