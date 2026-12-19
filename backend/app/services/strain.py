"""Emotional strain ESTIMATE (strain-estimate-v1).

What it is: a 0-100 summary of how much negative emotion (fear, sadness, anger) the face, voice
and speech-text models are detecting, combined with the same reliability-aware fusion as the
assessment (face 0.5, voice 0.3, text 0.2, x reliability; missing or unreliable modalities are
left out and the rest renormalised).

What it is NOT: a stress measurement. No model here was trained on stress labels, so this is a
documented heuristic on top of emotion predictions. It is labelled as an estimate everywhere and
will be replaced by Stress Evaluator V2 if one becomes available.

Formula
    strain = 100 x sum_e weight(e) x fused_probability(e)
    weight: fear 1.0, sad 0.9, angry 0.8, neutral 0.15, happy 0.0
Levels: < 35 low, 35-59 moderate, >= 60 high.
Live value: predictions from the last 90 s; trend compares with the 90 s before that
(rising / falling when the change is >= 10 points).
"""

from __future__ import annotations

from datetime import datetime, timedelta

from app.core.timeutil import as_utc
from app.models import ModalityPrediction, utcnow
from app.services.fusion import aggregate_face, fuse

STRAIN_VERSION = "strain-estimate-v1"
EMOTION_WEIGHTS = {"fear": 1.0, "sad": 0.9, "angry": 0.8, "neutral": 0.15, "happy": 0.0}
HIGH = 60
MODERATE = 35
WINDOW = timedelta(seconds=90)
TREND_POINTS = 10
DISCLAIMER = ("An estimate from facial, voice and speech emotion signals. It is not a medical or "
              "psychological measurement of stress.")


def level(score: float) -> str:
    return "high" if score >= HIGH else "moderate" if score >= MODERATE else "low"


def _mean(preds: list[ModalityPrediction], label: str) -> dict:
    ok = [p for p in preds if p.status == "ok" and p.probabilities]
    if not ok:
        return {"status": "unavailable" if not preds else "no_usable_data",
                "message": f"no usable {label} signal"}
    acc: dict[str, float] = {}
    for p in ok:
        for k, v in p.probabilities.items():
            acc[k] = acc.get(k, 0.0) + float(v) / len(ok)
    return {"status": "ok", "probabilities": acc,
            "confidence": sum(float(p.confidence or 0) for p in ok) / len(ok), "quality": 1.0, "count": len(ok)}


def modalities_from(preds: list[ModalityPrediction]) -> dict:
    face = [p for p in preds if p.modality == "face"]
    return {
        "face": aggregate_face([{"status": p.status, "probabilities": p.probabilities, "confidence": p.confidence}
                                for p in face]),
        "voice": _mean([p for p in preds if p.modality == "voice"], "voice"),
        "text": _mean([p for p in preds if p.modality == "text"], "speech-text"),
    }


def compute(preds: list[ModalityPrediction], factors: dict[str, float] | None = None) -> dict:
    fused = fuse(modalities_from(preds), factors)
    if fused.get("status") != "ok":
        return {"status": "insufficient_data", "version": STRAIN_VERSION, "score": None, "level": None,
                "used_modalities": [], "excluded_modalities": fused.get("excluded_modalities", {}),
                "disclaimer": DISCLAIMER}
    score = 100 * sum(EMOTION_WEIGHTS[k] * v for k, v in fused["probabilities"].items())
    return {"status": "ok", "version": STRAIN_VERSION, "score": round(score), "level": level(score),
            "used_modalities": fused["used_modalities"], "excluded_modalities": fused["excluded_modalities"],
            "reliability": fused["overall_reliability"], "disclaimer": DISCLAIMER}


def _between(preds, start: datetime, end: datetime):
    return [p for p in preds if start <= as_utc(p.created_at) < end]


def live(preds: list[ModalityPrediction], now: datetime | None = None, signals: dict | None = None) -> dict:
    """signals: per-person signal factors from services/personal.py (optional)."""
    from app.services import personal

    now = as_utc(now or utcnow())
    cur_preds = _between(preds, now - WINDOW, now + timedelta(seconds=1))
    prev_preds = _between(preds, now - 2 * WINDOW, now - WINDOW)
    cur_factors, dis = personal.factors_for(modalities_from(cur_preds), signals or {})
    prev_factors, _ = personal.factors_for(modalities_from(prev_preds), signals or {})
    current = compute(cur_preds, cur_factors)
    previous = compute(prev_preds, prev_factors)
    trend = None
    if current["status"] == "ok" and previous["status"] == "ok":
        diff = current["score"] - previous["score"]
        trend = "rising" if diff >= TREND_POINTS else "falling" if diff <= -TREND_POINTS else "steady"
    return {**current, "trend": trend, "window_seconds": int(WINDOW.total_seconds()), "disagreement": dis}
