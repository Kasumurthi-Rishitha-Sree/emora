"""Personalisation (personal-v1): judge each person against their own normal, not against strangers.

Three rules, all explainable and computed from the person's own saved sessions:

1. Personal baseline. With at least 3 earlier saved sessions in the last 60 days, the person's
   usual strain is the median of those scores, and their usual spread is max(8, standard deviation).
   A new score more than one spread above the usual is "above your usual"; more than one spread
   below is "below your usual"; otherwise "within your usual range".

2. Per-person signal weights (an N-of-1 adjustment). If a signal barely changes for this person
   across sessions (for example a face that always looks neutral), it carries little information
   about them. With at least 4 earlier sessions that include the signal, its weight is multiplied by
   clamp(std / 12, 0.35, 1.0), where std is the spread of that signal's own strain over those sessions.

3. Words win when signals disagree. When face and words are both usable and their strain differs by
   35 points or more, the face (and voice) weight is multiplied by 0.3 for this session, so the words
   decide. "Masking": the face looks calm (< 35) while the words sound distressed (>= 60).
   "Happy words": the face looks distressed (>= 60) while the words sound happy (< 35), for example
   happy tears.

None of this is a diagnosis. Every adjustment is reported back to the user in plain language.
"""

from __future__ import annotations

import statistics
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AssessmentSession, utcnow
from app.services.fusion import project_shared

PERSONAL_VERSION = "personal-v1"
EMOTION_WEIGHTS = {"fear": 1.0, "sad": 0.9, "angry": 0.8, "neutral": 0.15, "happy": 0.0}
HISTORY_DAYS = 60
HISTORY_LIMIT = 30
MIN_BASELINE_SESSIONS = 3
MIN_SIGNAL_SESSIONS = 4
MIN_SPREAD = 8.0
FACTOR_FLOOR = 0.35
FACTOR_SCALE = 12.0
DISAGREE_POINTS = 35
DISAGREE_FACTOR = 0.3
CALM, DISTRESSED = 35, 60
SIGNALS = ("face", "voice", "text")
LABELS = {"face": "face", "voice": "voice", "text": "words"}


def modality_strain(m: dict | None) -> float | None:
    """Strain (0-100) from one signal alone, or None when the signal is not usable."""
    if not m or m.get("status") != "ok" or not m.get("probabilities"):
        return None
    dist, _ = project_shared(m["probabilities"])
    return 100 * sum(EMOTION_WEIGHTS[k] * v for k, v in dist.items())


def history(db: Session, user_id: str, exclude_id: str | None = None) -> list[AssessmentSession]:
    since = utcnow() - timedelta(days=HISTORY_DAYS)
    q = (select(AssessmentSession).where(AssessmentSession.user_id == user_id,
                                         AssessmentSession.status == "completed",
                                         AssessmentSession.completed_at >= since)
         .order_by(AssessmentSession.completed_at.desc()).limit(HISTORY_LIMIT))
    return [s for s in db.scalars(q).all() if s.id != exclude_id and s.consolidated]


def signal_factors(past: list[AssessmentSession]) -> dict:
    """{signal: {"factor": f, "spread": std, "sessions": n, "message": ...}} for signals with enough history."""
    out: dict[str, dict] = {}
    for name in SIGNALS:
        values = [v for s in past
                  if (v := modality_strain(((s.consolidated or {}).get("modalities") or {}).get(name))) is not None]
        if len(values) < MIN_SIGNAL_SESSIONS:
            continue
        spread = statistics.pstdev(values)
        factor = round(min(1.0, max(FACTOR_FLOOR, spread / FACTOR_SCALE)), 2)
        msg = None
        if factor < 1.0:
            msg = (f"Your {LABELS[name]} changes little between sessions (about \u00b1{spread:.0f} points), "
                   f"so EMORA relies on it less for you ({int(factor * 100)}% weight).")
        out[name] = {"factor": factor, "spread": round(spread, 1), "sessions": len(values), "message": msg}
    return out


def disagreement(mods: dict) -> dict | None:
    face, text = modality_strain(mods.get("face")), modality_strain(mods.get("text"))
    if face is None or text is None or abs(face - text) < DISAGREE_POINTS:
        return None
    if face < CALM and text >= DISTRESSED:
        kind = "masking"
        msg = "Your face looked calm, but your words sounded distressed. EMORA trusts your words here."
    elif face >= DISTRESSED and text < CALM:
        kind = "happy_words"
        msg = "Your face looked upset, but your words sounded happy (happy tears?). EMORA trusts your words here."
    else:
        kind = "mismatch"
        msg = "Your face and your words told different stories. EMORA trusts your words here."
    return {"kind": kind, "face_strain": round(face), "words_strain": round(text), "message": msg}


def factors_for(mods: dict, signals: dict) -> tuple[dict[str, float], dict | None]:
    """Combined weight multipliers for this session, and the disagreement found (if any)."""
    factors = {n: signals[n]["factor"] for n in signals}
    dis = disagreement(mods)
    if dis:
        for n in ("face", "voice"):
            factors[n] = round(factors.get(n, 1.0) * DISAGREE_FACTOR, 3)
    return factors, dis


def baseline(past: list[AssessmentSession]) -> dict | None:
    scores = [float(sc) for s in past
              if (sc := (((s.consolidated or {}).get("strain") or {}).get("score"))) is not None]
    if len(scores) < MIN_BASELINE_SESSIONS:
        return None
    usual = statistics.median(scores)
    spread = max(MIN_SPREAD, statistics.pstdev(scores))
    return {"usual": round(usual), "spread": round(spread), "low": round(max(0, usual - spread)),
            "high": round(min(100, usual + spread)), "sessions": len(scores)}


def compare(score: float | None, base: dict | None) -> dict | None:
    if score is None or base is None:
        return None
    if score > base["usual"] + base["spread"]:
        position = "above"
        msg = f"{round(score)} is higher than your usual {base['usual']} (your normal range is {base['low']}-{base['high']})."
    elif score < base["usual"] - base["spread"]:
        position = "below"
        msg = f"{round(score)} is lighter than your usual {base['usual']} (your normal range is {base['low']}-{base['high']})."
    else:
        position = "within"
        msg = f"{round(score)} is within your usual range ({base['low']}-{base['high']})."
    return {"position": position, "message": msg}


def personalise(db: Session, user_id: str, mods: dict, exclude_id: str | None = None) -> dict:
    """Everything needed to personalise one session: factors for fusion plus explanations."""
    past = history(db, user_id, exclude_id)
    signals = signal_factors(past)
    factors, dis = factors_for(mods, signals)
    return {"version": PERSONAL_VERSION, "factors": factors, "signals": signals, "disagreement": dis,
            "baseline": baseline(past), "past_sessions": len(past)}
