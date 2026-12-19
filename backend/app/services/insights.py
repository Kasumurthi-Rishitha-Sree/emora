"""Unified insights computed from the user's own records.

Everything here is plain arithmetic over stored data. Missing data is reported
as missing (never as zero), small samples are flagged, and associations are
labelled as associations, not causes."""

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.timeutil import as_utc, iso, safe_zone
from app.models import AssessmentSession, CheckIn, InterventionInteraction, JournalEntry, StressAssessment, User, utcnow
from app.services.model_registry import stress_slot

PLEASANT = {"happy", "joyful", "content", "calm", "relieved", "grateful", "hopeful", "proud", "excited", "loved"}
UNPLEASANT = {"sad", "lonely", "disappointed", "grieving", "hurt", "anxious", "worried", "afraid", "overwhelmed",
              "stressed", "nervous", "angry", "frustrated", "irritated", "resentful", "ashamed", "guilty",
              "embarrassed", "fear"}
MIN_POINTS_FOR_TREND = 3


def _signals(db, user) -> dict:
    from app.services.signals import compute

    return compute(db, user)


def _screening(db, user, start) -> list[dict]:
    from app.models import ScreeningResult

    rows = db.scalars(select(ScreeningResult).where(ScreeningResult.user_id == user.id)
                      .order_by(ScreeningResult.created_at)).all()
    return [{"kind": r.kind, "score": r.score, "severity": r.severity, "at": iso(r.created_at)} for r in rows]


def _personal_baseline(sessions) -> dict | None:
    from app.services.personal import baseline

    done = sorted([s for s in sessions if s.consolidated], key=lambda s: s.started_at)
    return baseline(done[-30:])


def valence(emotion: str) -> str:
    if emotion in PLEASANT:
        return "pleasant"
    if emotion in UNPLEASANT:
        return "unpleasant"
    return "other"


def _local_day(dt: datetime, zone) -> date:
    return as_utc(dt).astimezone(zone).date()


TOP_LINES = 6
MAX_EVENTS = 300


def _fmt_local(dt: datetime, zone) -> str:
    return as_utc(dt).astimezone(zone).strftime("%a %d %b %Y, %I:%M %p").replace(" 0", " ")


def compute(db: Session, user: User, days: int, start: datetime | None = None) -> dict:
    """Insights over the last `days` days (or from `start`, e.g. the start of today in the user's time zone)."""
    from app.routers.journal import effective_emotions  # avoids import cycle

    zone = safe_zone(user.timezone)
    since = as_utc(start) if start else utcnow() - timedelta(days=days)

    checkins = db.scalars(select(CheckIn).where(CheckIn.user_id == user.id, CheckIn.created_at >= since)
                          .order_by(CheckIn.created_at)).all()
    entries = db.scalars(select(JournalEntry).where(JournalEntry.user_id == user.id, JournalEntry.status == "saved",
                                                    JournalEntry.created_at >= since)
                         .order_by(JournalEntry.created_at)).all()
    sessions = db.scalars(select(AssessmentSession).where(AssessmentSession.user_id == user.id,
                                                          AssessmentSession.status == "completed",
                                                          AssessmentSession.started_at >= since)
                          .order_by(AssessmentSession.started_at)).all()
    stress_rows = db.scalars(select(StressAssessment).where(StressAssessment.user_id == user.id,
                                                            StressAssessment.created_at >= since)
                             .order_by(StressAssessment.created_at)).all()
    actions = db.scalars(select(InterventionInteraction).where(InterventionInteraction.user_id == user.id,
                                                               InterventionInteraction.created_at >= since)).all()

    # ---- check-ins
    ci_freq: Counter = Counter()
    ci_daily: dict[date, dict] = defaultdict(lambda: {"count": 0, "intensities": [], "emotions": Counter()})
    events: list[dict] = []
    for c in checkins:
        d = _local_day(c.created_at, zone)
        events.append({"at": iso(c.created_at), "local_time": _fmt_local(c.created_at, zone), "date": d.isoformat(),
                       "source": "check-in", "emotions": list(c.emotions),
                       "detail": f"intensity {c.intensity}/5" if c.intensity else None})
        ci_daily[d]["count"] += 1
        if c.intensity:
            ci_daily[d]["intensities"].append(c.intensity)
        for e in c.emotions:
            ci_freq[e] += 1
            ci_daily[d]["emotions"][e] += 1
    intensities = [c.intensity for c in checkins if c.intensity]

    # ---- journal (user corrections take precedence over AI)
    j_freq: Counter = Counter()
    j_daily: dict[date, Counter] = defaultdict(Counter)
    analyzed = corrected = confirmed = inaccurate = 0
    ai_intensities: list[float] = []
    for e in entries:
        done = [a for a in e.analyses if a.status == "completed"]
        if not done:
            continue
        analyzed += 1
        a = done[-1]
        if a.corrections:
            v = a.corrections[-1].verdict
            corrected += v == "corrected"
            confirmed += v == "confirmed"
            inaccurate += v == "inaccurate"
        emo = effective_emotions(a)
        if not emo:
            continue
        if a.result and isinstance(a.result.get("intensity"), (int, float)):
            ai_intensities.append(float(a.result["intensity"]))
        d = _local_day(e.created_at, zone)
        events.append({"at": iso(e.created_at), "local_time": _fmt_local(e.created_at, zone), "date": d.isoformat(),
                       "source": "journal", "emotions": [emo["primary"], *emo["secondary"]],
                       "detail": "your correction" if a.corrections and a.corrections[-1].verdict == "corrected"
                       else "AI reflection"})
        for em in [emo["primary"], *emo["secondary"]]:
            j_freq[em] += 1
            j_daily[d][em] += 1

    # ---- combined daily emotional balance (counts of labels, by source)
    all_days = sorted(set(ci_daily) | set(j_daily))
    timeline = []
    for d in all_days:
        labels = Counter(ci_daily[d]["emotions"]) if d in ci_daily else Counter()
        labels.update(j_daily.get(d, Counter()))
        bal = Counter(valence(e) for e in labels.elements())
        timeline.append({
            "date": d.isoformat(),
            "pleasant": bal.get("pleasant", 0), "unpleasant": bal.get("unpleasant", 0), "other": bal.get("other", 0),
            "checkins": ci_daily[d]["count"] if d in ci_daily else 0,
            "avg_checkin_intensity": (round(sum(ci_daily[d]["intensities"]) / len(ci_daily[d]["intensities"]), 2)
                                      if d in ci_daily and ci_daily[d]["intensities"] else None),
            "journal_labels": sum(j_daily.get(d, Counter()).values()),
        })

    # ---- assessments
    dom: Counter = Counter()
    assess_items = []
    s_daily: dict[date, Counter] = defaultdict(Counter)
    strain_daily: dict[date, list[float]] = defaultdict(list)
    strain_sessions: list[dict] = []
    for s in sessions:
        fusion = (s.consolidated or {}).get("fusion", {})
        strain = (s.consolidated or {}).get("strain") or {}
        d = _local_day(s.started_at, zone)
        if strain.get("score") is not None:
            strain_daily[d].append(float(strain["score"]))
            strain_sessions.append({"at": iso(s.started_at), "date": d.isoformat(),
                                    "local_time": _fmt_local(s.started_at, zone),
                                    "score": round(float(strain["score"])), "level": strain.get("level")})
        if fusion.get("status") == "ok":
            dom[fusion["dominant"]] += 1
            s_daily[d][fusion["dominant"]] += 1
            events.append({"at": iso(s.started_at), "local_time": _fmt_local(s.started_at, zone), "date": d.isoformat(),
                           "source": "live session", "emotions": [fusion["dominant"]],
                           "detail": (f"strain {round(strain['score'])} ({strain.get('level')})"
                                      if strain.get("score") is not None else None)})
        assess_items.append({"id": s.id, "date": iso(s.started_at), "dominant": fusion.get("dominant"),
                             "reliability": fusion.get("overall_reliability"),
                             "available_modalities": (s.consolidated or {}).get("available_modalities", [])})

    # ---- interventions
    act_counter: Counter = Counter(a.action for a in actions)
    by_activity: Counter = Counter(a.activity_id for a in actions if a.action == "completed")
    activity_days = {_local_day(a.created_at, zone) for a in actions if a.action == "completed"}

    # ---- association (descriptive only)
    association = None
    with_act = [r["avg_checkin_intensity"] for r in timeline
                if r["avg_checkin_intensity"] is not None and date.fromisoformat(r["date"]) in activity_days]
    without = [r["avg_checkin_intensity"] for r in timeline
               if r["avg_checkin_intensity"] is not None and date.fromisoformat(r["date"]) not in activity_days]
    if len(with_act) >= 3 and len(without) >= 3:
        association = {
            "description": "Average check-in intensity on days with vs without a completed wellness activity",
            "with_activity": round(sum(with_act) / len(with_act), 2), "days_with": len(with_act),
            "without_activity": round(sum(without) / len(without), 2), "days_without": len(without),
            "caveat": "This is an association in your own data, not proof that one caused the other.",
        }

    # ---- emotions per day (line trends): counts of each of the most frequent emotions per local day
    per_day: dict[date, Counter] = defaultdict(Counter)
    for d, row in ci_daily.items():
        per_day[d].update(row["emotions"])
    for src in (j_daily, s_daily):
        for d, cnt in src.items():
            per_day[d].update(cnt)
    overall: Counter = Counter()
    for cnt in per_day.values():
        overall.update(cnt)
    line_keys = [e for e, _ in overall.most_common(TOP_LINES)]
    emotion_lines = [{"date": d.isoformat(), **{k: per_day[d].get(k, 0) for k in line_keys}}
                     for d in sorted(per_day)]
    strain_by_day = [{"date": d.isoformat(), "avg_strain": round(sum(v) / len(v)), "sessions": len(v)}
                     for d, v in sorted(strain_daily.items())]
    events.sort(key=lambda e: e["at"] or "", reverse=True)

    stress_status = stress_slot.status()
    observations: list[str] = []
    if ci_freq:
        top, n = ci_freq.most_common(1)[0]
        observations.append(f"Your most frequent check-in feeling in the last {days} days was '{top}' "
                            f"({n} {'time' if n == 1 else 'times'}).")
    if j_freq:
        top, n = j_freq.most_common(1)[0]
        observations.append(f"In analysed journal entries, '{top}' appeared most often ({n} {'time' if n == 1 else 'times'}).")
    if len(timeline) >= MIN_POINTS_FOR_TREND:
        pl = sum(r["pleasant"] for r in timeline)
        un = sum(r["unpleasant"] for r in timeline)
        observations.append(f"Across {len(timeline)} days with records: {pl} pleasant vs {un} unpleasant emotion labels.")
    if act_counter.get("completed"):
        observations.append(f"You completed {act_counter['completed']} wellness activities.")

    return {
        "range": {"days": days, "from": iso(since), "to": iso(utcnow()), "timezone": user.timezone},
        "sufficiency": {
            "checkins": len(checkins), "journal_analyzed": analyzed, "assessments": len(sessions),
            "stress_assessments": len(stress_rows), "days_with_data": len(timeline),
            "enough_for_trends": len(timeline) >= MIN_POINTS_FOR_TREND,
            "min_days_for_trends": MIN_POINTS_FOR_TREND,
        },
        "checkins": {
            "count": len(checkins),
            "emotion_frequency": [{"emotion": e, "count": n, "valence": valence(e)} for e, n in ci_freq.most_common()],
            "avg_intensity": round(sum(intensities) / len(intensities), 2) if intensities else None,
        },
        "journal": {
            "entries_saved": len(entries), "analyzed": analyzed, "corrected": corrected, "confirmed": confirmed,
            "marked_inaccurate": inaccurate,
            "emotion_frequency": [{"emotion": e, "count": n, "valence": valence(e)} for e, n in j_freq.most_common()],
            "avg_ai_intensity": round(sum(ai_intensities) / len(ai_intensities), 2) if ai_intensities else None,
            "note": "Uses your corrections where you gave them; otherwise the AI interpretation.",
        },
        "timeline": timeline,
        "emotion_lines": {"keys": line_keys, "days": emotion_lines,
                          "note": "How many times each of your most frequent emotions was recorded per day "
                                  "(check-ins, journal reflections and saved live sessions)."},
        "strain_by_day": strain_by_day,
        # every saved live session in order, so changes show even within a single day
        "strain_sessions": sorted(strain_sessions, key=lambda r: r["at"] or ""),
        # the person's own usual range (personal-v1), shown as a band on the chart
        "strain_baseline": _personal_baseline(sessions),
        "signals": _signals(db, user),
        "screening": _screening(db, user, start),
        "events": events[:MAX_EVENTS],
        "assessments": {"completed": len(sessions), "dominant_expression_frequency": dict(dom),
                        "items": assess_items[-20:],
                        "note": "Observable facial/voice signals from assessment sessions, not inner feelings."},
        "stress": {"available": stress_status.available, "message": stress_status.message, "count": len(stress_rows),
                   "items": [{"date": iso(r.created_at), "output": r.output, "model_version": r.model_version}
                             for r in stress_rows]},
        "interventions": {"started": act_counter.get("started", 0), "completed": act_counter.get("completed", 0),
                          "dismissed": act_counter.get("dismissed", 0), "snoozed": act_counter.get("snoozed", 0),
                          "completed_by_activity": dict(by_activity)},
        "association": association,
        "observations": observations,
        "source": "computed",
    }
