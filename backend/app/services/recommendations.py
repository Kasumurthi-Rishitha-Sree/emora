"""Wellness recommendation engine (rule-based, explainable).

Signals come from the user's own recent records: check-ins (strongest, the
user's own words), journal emotions (user corrections > confirmed > AI with
enough confidence) and completed assessments (weak; only medium/high
reliability). Every suggestion carries a human-readable reason. Floating nudges
need stronger evidence than suggestions and respect cooldowns, a daily limit,
quiet hours and user preferences."""

from dataclasses import dataclass, field
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.timeutil import as_utc, safe_zone
from app.models import AssessmentSession, ChatMessage, CheckIn, InterventionInteraction, JournalEntry, User, utcnow
from app.services.insights import UNPLEASANT

ACTIVITIES: dict[str, dict] = {
    "box_breathing": {
        "title": "Box breathing", "category": "breathing", "minutes": 2,
        "description": "Breathe in for 4, hold for 4, out for 4, hold for 4. Slows things down when your mind is racing.",
        "triggers": {"anxious", "stressed", "overwhelmed", "nervous", "afraid", "angry", "worried", "frustrated"},
    },
    "grounding_54321": {
        "title": "5-4-3-2-1 grounding", "category": "grounding", "minutes": 3,
        "description": "Notice 5 things you see, 4 you can touch, 3 you hear, 2 you smell and 1 you taste.",
        "triggers": {"anxious", "overwhelmed", "afraid", "numb", "confused", "nervous"},
    },
    "mindful_minute": {
        "title": "One mindful minute", "category": "mindfulness", "minutes": 1,
        "description": "Sit still for a minute and gently notice your breath and body without judging anything.",
        "triggers": {"stressed", "irritated", "frustrated", "worried", "restless"},
    },
    "stretch_break": {
        "title": "Gentle stretch", "category": "stretching", "minutes": 3,
        "description": "Neck rolls, shoulder shrugs and a slow forward fold to release tension you may be holding.",
        "triggers": {"tired", "stressed", "bored", "irritated"},
    },
    "journaling_prompt": {
        "title": "Write it out", "category": "journaling", "minutes": 5,
        "description": "Open your journal and write freely for five minutes. Try: 'What is weighing on me right now?'",
        "triggers": {"sad", "confused", "disappointed", "hurt", "lonely", "overwhelmed", "guilty", "ashamed"},
        "link": "/journal",
    },
    "positive_reflection": {
        "title": "Three good things", "category": "positive_reflection", "minutes": 3,
        "description": "Write down three things that went okay today, however small, and why they mattered.",
        "triggers": {"sad", "disappointed", "ashamed", "guilty", "grateful", "content", "hopeful"},
        "link": "/journal",
    },
    "short_break": {
        "title": "Take a short break", "category": "break", "minutes": 10,
        "description": "Step away from the screen for ten minutes. Walk, look outside, or just rest your eyes.",
        "triggers": {"tired", "overwhelmed", "stressed", "frustrated", "bored"},
    },
    "drink_water": {
        "title": "Have a glass of water", "category": "simple_care", "minutes": 1,
        "description": "A small physical reset: drink some water and take a couple of slow breaths.",
        "triggers": {"tired"},
    },
    "talk_to_emora": {
        "title": "Talk it through with EMORA", "category": "conversation", "minutes": 5,
        "description": "Sometimes putting feelings into words helps. EMORA can just listen if you prefer.",
        "triggers": {"lonely", "sad", "confused", "hurt", "worried"},
        "link": "/session",
    },
    "contact_trusted_person": {
        "title": "Reach out to someone you trust", "category": "connection", "minutes": 5,
        "description": "Send a message or call a friend or family member. You do not have to explain everything.",
        "triggers": {"lonely", "grieving", "hurt", "sad"},
    },
    "professional_support": {
        "title": "Consider talking to a professional", "category": "professional", "minutes": 0,
        "description": "If difficult feelings keep coming back, a counsellor can help. Tele-MANAS (14416) is free and 24x7.",
        "triggers": set(),
        "link": "/consultation",
    },
}
DEFAULT_SET = ["box_breathing", "mindful_minute", "journaling_prompt", "stretch_break"]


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
    for c in db.scalars(select(CheckIn).where(CheckIn.user_id == user.id, CheckIn.created_at >= now - timedelta(hours=48))
                        .order_by(CheckIn.created_at.desc()).limit(5)):
        age_h = (now - as_utc(c.created_at)).total_seconds() / 3600
        factor = (c.intensity or 3) / 3
        for e in c.emotions:
            ctx.signals.append(Signal(e, 1.0 * factor, f"you checked in feeling {e}"
                                      + (f" ({c.intensity}/5)" if c.intensity else "")))
            if e in UNPLEASANT and (c.intensity or 0) >= 3 and age_h <= 6:
                ctx.strong_unpleasant.append(f"you checked in feeling {e} ({c.intensity}/5)")
    for e in db.scalars(select(JournalEntry).where(JournalEntry.user_id == user.id, JournalEntry.status == "saved",
                                                   JournalEntry.updated_at >= now - timedelta(hours=48))
                        .order_by(JournalEntry.updated_at.desc()).limit(3)):
        done = [a for a in e.analyses if a.status == "completed"]
        if not done:
            continue
        emo = effective_emotions(done[-1])
        if not emo:
            continue
        conf = float((done[-1].result or {}).get("confidence", 0))
        trusted = emo["source"] in ("user_corrected", "user_confirmed") or conf >= 0.7
        w = 1.0 if emo["source"] != "ai" else 0.8 * conf
        ctx.signals.append(Signal(emo["primary"], w, f"your recent journal entry suggested feeling {emo['primary']}"))
        for s in emo["secondary"][:2]:
            ctx.signals.append(Signal(s, w * 0.5, f"your recent journal entry also suggested {s}"))
        age_h = (now - as_utc(e.updated_at)).total_seconds() / 3600
        if trusted and emo["primary"] in UNPLEASANT and age_h <= 12:
            ctx.strong_unpleasant.append(f"your journal entry suggested feeling {emo['primary']}")
    for s in db.scalars(select(AssessmentSession).where(AssessmentSession.user_id == user.id,
                                                        AssessmentSession.status == "completed",
                                                        AssessmentSession.started_at >= now - timedelta(hours=24))
                        .limit(3)):
        fusion = (s.consolidated or {}).get("fusion", {})
        if fusion.get("status") == "ok" and fusion.get("overall_reliability") in ("medium", "high"):
            dom = fusion["dominant"]
            mapped = {"angry": "angry", "fear": "afraid", "sad": "sad", "happy": "happy"}.get(dom)
            if mapped:
                ctx.signals.append(Signal(mapped, 0.3, f"your last assessment showed mostly '{dom}' expressions"))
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


def activity_out(aid: str, reason: str, basis: str) -> dict:
    a = ACTIVITIES[aid]
    return {"activity_id": aid, "title": a["title"], "category": a["category"], "minutes": a["minutes"],
            "description": a["description"], "link": a.get("link"), "reason": reason, "basis": basis}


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
    ranked = [aid for aid, _ in sorted(scores.items(), key=lambda kv: -kv[1]) if aid not in blocked]
    items = [activity_out(aid, f"Suggested because {reasons[aid]}.", "personal") for aid in ranked[:limit]]
    if len(items) < limit:
        for aid in DEFAULT_SET:
            if aid not in blocked and all(i["activity_id"] != aid for i in items):
                items.append(activity_out(aid, "A general wellbeing activity.", "general"))
            if len(items) >= limit:
                break
    return {"items": items, "has_personal_context": bool(ctx.signals), "skipped": blocked,
            "catalog": [activity_out(aid, "", "catalog") for aid in ACTIVITIES]}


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
