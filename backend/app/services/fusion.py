"""Reliability-aware, rule-based fusion of assessment modalities (assessment-v1).

Why rule-based: there is no synchronised, labelled multimodal dataset, so a
learned fusion model cannot be trained or validated. This is a documented
baseline, NOT a validated estimate of anyone's emotional state.

Method
1. Each modality yields a probability distribution over the shared label set
   SHARED = angry, fear, happy, neutral, sad. (Face labels outside it, i.e.
   disgust and surprise, are kept in the face output but not fused.)
2. Each modality gets reliability r = confidence x quality, in [0, 1]:
   - face: confidence = mean top-class probability over usable frames;
           quality = usable frames / frames received.
   - voice: confidence and quality reported by the voice model (none yet).
3. Base weights come from the original project's multimodal configuration:
   face 0.5, voice 0.3, text 0.2. Effective weight w = base x r. A modality
   with r < 0.2 is excluded as low reliability. Weights are renormalised over
   the modalities actually used, so missing modalities never count as "neutral".
4. Overall reliability = sum(base x r for used) / sum(all base weights):
   >= 0.6 high, >= 0.3 medium, otherwise low. A single modality can never be "high".
"""

FUSION_VERSION = "assessment-v1"
SHARED = ["angry", "fear", "happy", "neutral", "sad"]
BASE_WEIGHTS = {"face": 0.5, "voice": 0.3, "text": 0.2}
MIN_RELIABILITY = 0.2


def project_shared(probs: dict[str, float]) -> tuple[dict[str, float], float]:
    """Restrict to SHARED labels and renormalise. Returns (dist, mass_outside_shared)."""
    inside = {k: float(probs.get(k, 0.0)) for k in SHARED}
    total = sum(inside.values())
    outside = max(0.0, 1.0 - total) if sum(probs.values()) <= 1.0001 else 0.0
    if total <= 0:
        return {k: 0.0 for k in SHARED}, outside
    return {k: v / total for k, v in inside.items()}, outside


def aggregate_face(frames: list[dict]) -> dict:
    """frames: [{status, probabilities, confidence}] for one session."""
    received = len(frames)
    usable = [f for f in frames if f.get("status") == "ok" and f.get("probabilities")]
    counts: dict[str, int] = {}
    for f in frames:
        counts[f.get("status", "unknown")] = counts.get(f.get("status", "unknown"), 0) + 1
    if not usable:
        reason = "no frames received" if not received else "no usable frames (no face / low quality)"
        return {"status": "unavailable" if not received else "no_usable_frames", "frames_received": received,
                "frame_status_counts": counts, "message": reason}
    total_w = 0.0
    acc: dict[str, float] = {}
    for f in usable:
        w = float(f.get("confidence") or 0.0) or 1e-6
        total_w += w
        for k, v in f["probabilities"].items():
            acc[k] = acc.get(k, 0.0) + w * float(v)
    dist = {k: round(v / total_w, 4) for k, v in acc.items()}
    confidence = sum(float(f.get("confidence") or 0) for f in usable) / len(usable)
    quality = len(usable) / received
    return {"status": "ok", "probabilities": dist, "confidence": round(confidence, 4), "quality": round(quality, 4),
            "frames_received": received, "frames_used": len(usable), "frame_status_counts": counts}


def fuse(modalities: dict[str, dict], factors: dict[str, float] | None = None) -> dict:
    """modalities: {"face": {...}, "voice": {...}, "text": {...}} with status/probabilities/confidence/quality.
    factors: optional per-person weight multipliers (see services/personal.py); they change how much each
    signal counts, not the reliability score."""
    used, excluded = {}, {}
    for name, base in BASE_WEIGHTS.items():
        m = modalities.get(name)
        if not m or m.get("status") != "ok" or not m.get("probabilities"):
            excluded[name] = (m or {}).get("message") or (m or {}).get("status") or "not provided"
            continue
        r = float(m.get("confidence") or 0) * float(m.get("quality") if m.get("quality") is not None else 1.0)
        if r < MIN_RELIABILITY:
            excluded[name] = f"low reliability ({r:.2f})"
            continue
        used[name] = (base, r)
    if not used:
        return {"status": "insufficient_data", "fusion_version": FUSION_VERSION, "used_modalities": [],
                "excluded_modalities": excluded, "probabilities": None, "dominant": None,
                "overall_reliability": "none", "reliability_score": 0.0}
    factors = factors or {}
    eff = {n: b * r for n, (b, r) in used.items()}
    mix = {n: eff[n] * float(factors.get(n, 1.0)) for n in used}
    norm = sum(mix.values())
    fused = {k: 0.0 for k in SHARED}
    for n in used:
        dist, _ = project_shared(modalities[n]["probabilities"])
        for k in SHARED:
            fused[k] += (mix[n] / norm) * dist[k]
    fused = {k: round(v, 4) for k, v in fused.items()}
    dominant = max(fused, key=fused.get)
    score = sum(eff.values()) / sum(BASE_WEIGHTS.values())
    level = "high" if score >= 0.6 else "medium" if score >= 0.3 else "low"
    return {"status": "ok", "fusion_version": FUSION_VERSION, "used_modalities": sorted(used),
            "excluded_modalities": excluded, "weights": {n: round(mix[n] / norm, 4) for n in used},
            "probabilities": fused, "dominant": dominant, "overall_reliability": level,
            "reliability_score": round(score, 4)}


def describe(fused: dict, modality_summary: dict) -> str:
    """Plain-language, non-diagnostic summary computed from the numbers (no AI)."""
    parts: list[str] = []
    if fused.get("status") == "ok":
        dom = fused["dominant"]
        pct = round(fused["probabilities"][dom] * 100)
        src = " and ".join(fused["used_modalities"])
        parts.append(f"Based on {src} signals, the most prominent expression was '{dom}' (~{pct}%). "
                     f"Overall reliability: {fused['overall_reliability']}.")
    else:
        parts.append("Not enough reliable signal was captured to summarise this session.")
    for name, reason in fused.get("excluded_modalities", {}).items():
        label = {"face": "Facial expression", "voice": "Voice emotion", "text": "Speech text"}.get(name, name)
        parts.append(f"{label}: {reason}.")
    parts.append("These are observable signals, not a measure of how you feel inside.")
    return " ".join(parts)
