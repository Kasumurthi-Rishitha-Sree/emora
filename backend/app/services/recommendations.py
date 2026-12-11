"""Adaptive wellness recommendations (rule-based, explainable, personal).

What drives the ranking, all from the user's own records:
1. Recent feelings over the last 7 days, with recent ones weighing more (half-life 24 h): check-ins (the
   user's own words, strongest), journal emotions (user corrections > confirmed > confident AI), and saved
   live sessions (dominant expression, and a high strain estimate counts as feeling stressed).
2. What has worked for THIS person: "this helped" feedback raises an activity, "not really" lowers it;
   repeatedly dismissed activities sink; completing something today lowers it for variety.
Every suggestion carries a plain reason, and the catalogue explains why each activity works, with references.
Floating nudges need stronger evidence and respect cooldowns, a daily limit, quiet hours and preferences."""

from dataclasses import dataclass, field
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.timeutil import as_utc, safe_zone
from app.models import AssessmentSession, ChatMessage, CheckIn, InterventionInteraction, JournalEntry, User, utcnow
from app.services.insights import UNPLEASANT

from app.services.wellness_catalog import ACTIVITIES, DEFAULT_SET  # noqa: E402,F401  (re-exported)

SIGNAL_WINDOW = timedelta(days=7)
HALF_LIFE_HOURS = 24.0  # a feeling from yesterday counts half as much as one from now
HISTORY_WINDOW = timedelta(days=60)


def _decay(age_hours: float) -> float:
    return 0.5 ** (max(age_hours, 0.0) / HALF_LIFE_HOURS)


@dataclass
class Signal:
    emotion: str
    weight: float
    reason: str


@dataclass
class Context:
    signals: list[Signal] = field(default_factory=list)
    strong_unpleasant: list[str] = field(default_factory=list)  # reasons that justify a nudge
    distress_days: int = 0
    recent_safety_flag: bool = False


def gather_context(db: Session, user: User) -> Context:
    from app.routers.journal import effective_emotions

    now = utcnow()
    ctx = Context()
    for c in db.scalars(select(CheckIn).where(CheckIn.user_id == user.id, CheckIn.created_at >= now - SIGNAL_WINDOW)
                        .order_by(CheckIn.created_at.desc()).limit(20)):
        age_h = (now - as_utc(c.created_at)).total_seconds() / 3600
        factor = (c.intensity or 3) / 3
        when = "" if age_h < 12 else " yesterday" if age_h < 36 else f" {int(age_h // 24)} days ago"
        for e in c.emotions:
            ctx.signals.append(Signal(e, 1.0 * factor * _decay(age_h), f"you checked in feeling {e}"
                                      + (f" ({c.intensity}/5)" if c.intensity else "") + when))
            if e in UNPLEASANT and (c.intensity or 0) >= 3 and age_h <= 6:
                ctx.strong_unpleasant.append(f"you checked in feeling {e} ({c.intensity}/5)")
    for e in db.scalars(select(JournalEntry).where(JournalEntry.user_id == user.id, JournalEntry.status == "saved",
                                                   JournalEntry.updated_at >= now - SIGNAL_WINDOW)
                        .order_by(JournalEntry.updated_at.desc()).limit(8)):
        done = [a for a in e.analyses if a.status == "completed"]
        if not done:
            continue
        emo = effective_emotions(done[-1])
        if not emo:
            continue
        conf = float((done[-1].result or {}).get("confidence", 0))
        trusted = emo["source"] in ("user_corrected", "user_confirmed") or conf >= 0.7
        w = (1.0 if emo["source"] != "ai" else 0.8 * conf) * _decay((now - as_utc(e.updated_at)).total_seconds() / 3600)
        ctx.signals.append(Signal(emo["primary"], w, f"your recent journal entry suggested feeling {emo['primary']}"))
        for s in emo["secondary"][:2]:
            ctx.signals.append(Signal(s, w * 0.5, f"your recent journal entry also suggested {s}"))
        age_h = (now - as_utc(e.updated_at)).total_seconds() / 3600
        if trusted and emo["primary"] in UNPLEASANT and age_h <= 12:
            ctx.strong_unpleasant.append(f"your journal entry suggested feeling {emo['primary']}")
    for s in db.scalars(select(AssessmentSession).where(AssessmentSession.user_id == user.id,
                                                        AssessmentSession.status == "completed",
                                                        AssessmentSession.started_at >= now - timedelta(hours=72))
                        .order_by(AssessmentSession.started_at.desc()).limit(5)):
        d = _decay((now - as_utc(s.started_at)).total_seconds() / 3600)
        fusion = (s.consolidated or {}).get("fusion", {})
        if fusion.get("status") == "ok" and fusion.get("overall_reliability") in ("medium", "high"):
            dom = fusion["dominant"]
            mapped = {"angry": "angry", "fear": "afraid", "sad": "sad", "happy": "happy"}.get(dom)
            if mapped:
                ctx.signals.append(Signal(mapped, 0.4 * d, f"your recent live session showed mostly '{dom}'"))
        strain = (s.consolidated or {}).get("strain") or {}
        if strain.get("score") is not None and strain["score"] >= 60:
            ctx.signals.append(Signal("stressed", 0.8 * d,
                                      f"your strain estimate was high ({round(strain['score'])}) in a recent session"))
    # repeated distress across days -> professional support suggestion
    zone = safe_zone(user.timezone)
    days = set()
    for c in db.scalars(select(CheckIn).where(CheckIn.user_id == user.id, CheckIn.created_at >= now - timedelta(days=7))):
        if (c.intensity or 0) >= 4 and any(e in UNPLEASANT for e in c.emotions):
            days.add(as_utc(c.created_at).astimezone(zone).date())
    ctx.distress_days = len(days)
    ctx.recent_safety_flag = db.scalar(select(ChatMessage.id).where(
        ChatMessage.user_id == user.id, ChatMessage.safety_flag.is_not(None),
        ChatMessage.created_at >= now - timedelta(days=7)).limit(1)) is not None
    return ctx


def _blocked_activities(db: Session, user: User) -> dict[str, str]:
    now = utcnow()
    blocked: dict[str, str] = {}
    rows = db.scalars(select(InterventionInteraction).where(
        InterventionInteraction.user_id == user.id,
        InterventionInteraction.created_at >= now - timedelta(hours=24))).all()
    for r in rows:
        if r.action == "dismissed":
            blocked[r.activity_id] = "dismissed in the last 24 hours"
        elif r.action == "snoozed" and r.snooze_until and as_utc(r.snooze_until) > now:
            blocked[r.activity_id] = "snoozed"
        elif r.action == "completed" and (now - as_utc(r.created_at)) < timedelta(hours=4):
            blocked.setdefault(r.activity_id, "completed recently")
    return blocked


def personal_history(db: Session, user: User) -> dict[str, dict]:
    """Per activity over 60 days: completed / helped / not_helpful / dismissed counts, and done today."""
    now = utcnow()
    zone = safe_zone(user.timezone)
    today = now.astimezone(zone).date()
    out: dict[str, dict] = {}
    for r in db.scalars(select(InterventionInteraction).where(
            InterventionInteraction.user_id == user.id, InterventionInteraction.created_at >= now - HISTORY_WINDOW)):
        h = out.setdefault(r.activity_id, {"completed": 0, "helped": 0, "not_helpful": 0, "dismissed": 0,
                                           "done_today": False})
        if r.action in h and r.action != "done_today":
            h[r.action] += 1
        if r.action == "completed" and as_utc(r.created_at).astimezone(zone).date() == today:
            h["done_today"] = True
    return out


def history_factor(h: dict | None) -> tuple[float, str | None]:
    """How much this person's own experience raises or lowers an activity, plus a note for them."""
    if not h:
        return 1.0, None
    f = 1.0 + 0.3 * min(h["helped"], 5) - 0.35 * min(h["not_helpful"], 3) + 0.04 * min(h["completed"], 8) \
        - 0.08 * min(h["dismissed"], 5)
    if h["done_today"]:
        f *= 0.5
    f = max(0.25, min(f, 2.5))
    note = None
    if h["helped"]:
        note = f"You said this helped you {h['helped']} time{'s' * (h['helped'] != 1)}."
    elif h["not_helpful"] and h["not_helpful"] >= h["helped"]:
        note = "You said this didn't help much last time, so it is ranked lower."
    elif h["done_today"]:
        note = "You already did this today."
    return f, note


def activity_out(aid: str, reason: str, basis: str, personal_note: str | None = None) -> dict:
    a = ACTIVITIES[aid]
    return {"activity_id": aid, "title": a["title"], "category": a["category"], "minutes": a["minutes"],
            "description": a["description"], "link": a.get("link"), "reason": reason, "basis": basis,
            "why": a.get("why"), "references": a.get("references", []), "personal_note": personal_note}


def recommend(db: Session, user: User, limit: int = 4) -> dict:
    ctx = gather_context(db, user)
    blocked = _blocked_activities(db, user)
    scores: dict[str, float] = {}
    reasons: dict[str, str] = {}
    for sig in ctx.signals:
        for aid, a in ACTIVITIES.items():
            if sig.emotion in a["triggers"]:
                scores[aid] = scores.get(aid, 0.0) + sig.weight
                if aid not in reasons or sig.weight > 0.5:
                    reasons[aid] = sig.reason
    if ctx.distress_days >= 3 or ctx.recent_safety_flag:
        scores["professional_support"] = 10.0
        reasons["professional_support"] = ("you have shared some difficult moments recently"
                                           if ctx.recent_safety_flag else
                                           f"you reported strong difficult feelings on {ctx.distress_days} days this week")
    history = personal_history(db, user)
    notes: dict[str, str | None] = {}
    for aid in list(scores):
        f, notes[aid] = history_factor(history.get(aid))
        if aid != "professional_support":
            scores[aid] *= f
    ranked = [aid for aid, _ in sorted(scores.items(), key=lambda kv: -kv[1]) if aid not in blocked]
    items = [activity_out(aid, f"Suggested because {reasons[aid]}.", "personal", notes.get(aid))
             for aid in ranked[:limit]]
    if len(items) < limit:
        # no strong signal: prefer what has helped this person before, then the general set
        helped = sorted((aid for aid, h in history.items() if h["helped"] and aid in ACTIVITIES),
                        key=lambda a: -history[a]["helped"])
        for aid in [*helped, *DEFAULT_SET]:
            if aid not in blocked and all(i["activity_id"] != aid for i in items):
                _, note = history_factor(history.get(aid))
                items.append(activity_out(aid, "Something that has helped you before." if aid in helped
                                          else "A general wellbeing activity.", "general", note))
            if len(items) >= limit:
                break
    return {"items": items, "has_personal_context": bool(ctx.signals), "skipped": blocked,
            "catalog": [activity_out(aid, "", "catalog", history_factor(history.get(aid))[1]) for aid in ACTIVITIES]}


NUDGE_COOLDOWN = timedelta(hours=2)


def pick_nudge(db: Session, user: User) -> dict:
    if not user.nudges_enabled:
        return {"nudge": None, "reason": "nudges are turned off"}
    now = utcnow()
    zone = safe_zone(user.timezone)
    hour = now.astimezone(zone).hour
    qs, qe = user.quiet_hours_start, user.quiet_hours_end
    in_quiet = (qs <= hour or hour < qe) if qs > qe else (qs <= hour < qe) if qs != qe else False
    if in_quiet:
        return {"nudge": None, "reason": "quiet hours"}
    local_midnight = now.astimezone(zone).replace(hour=0, minute=0, second=0, microsecond=0)
    shown = db.scalars(select(InterventionInteraction).where(
        InterventionInteraction.user_id == user.id, InterventionInteraction.source == "nudge",
        InterventionInteraction.action == "shown", InterventionInteraction.created_at >= local_midnight)
        .order_by(InterventionInteraction.created_at.desc())).all()
    if len(shown) >= user.max_nudges_per_day:
        return {"nudge": None, "reason": "daily nudge limit reached"}
    if shown and now - as_utc(shown[0].created_at) < NUDGE_COOLDOWN:
        return {"nudge": None, "reason": "cooldown"}
    ctx = gather_context(db, user)
    if not ctx.strong_unpleasant and not (ctx.distress_days >= 3 or ctx.recent_safety_flag):
        return {"nudge": None, "reason": "no strong recent signal"}
    rec = recommend(db, user, limit=4)
    shown_today = {s.activity_id for s in shown}
    choice = next((i for i in rec["items"] if i["basis"] == "personal" and i["activity_id"] not in shown_today), None)
    if not choice:
        return {"nudge": None, "reason": "no new suggestion"}
    db.add(InterventionInteraction(user_id=user.id, activity_id=choice["activity_id"], source="nudge",
                                   action="shown", reason=choice["reason"][:300]))
    db.commit()
    return {"nudge": choice, "reason": None}
