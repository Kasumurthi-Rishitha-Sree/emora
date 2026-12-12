"""Face Analysis Lab: a local, demo-only record of how every face frame in a live session was analysed.

Only active when FACE_LAB=true. For each frame it keeps a small thumbnail (face box drawn on it) and the
measurements the face model made (brightness, face size, sharpness, raw and mapped probabilities, the
accept/drop decision). When the session is saved it writes the step-by-step aggregation. Everything
lives under FACE_LAB_DIR on this computer, is git-ignored, and is deleted when the session is discarded
or from the Lab's "Delete all" button.
"""

from __future__ import annotations

import json
import logging
import shutil
import threading
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import get_settings
from app.services.face_model import MIN_BRIGHTNESS, MIN_FACE_PX, MIN_SHARPNESS, FaceResult
from app.services.fusion import SHARED, aggregate_face, project_shared

log = logging.getLogger("emora.face_lab")
_lock = threading.Lock()
THUMB_WIDTH = 320
THRESHOLDS = {"brightness": MIN_BRIGHTNESS, "face_px": MIN_FACE_PX, "sharpness": MIN_SHARPNESS}


def enabled() -> bool:
    return bool(get_settings().face_lab)


def root() -> Path:
    p = Path(get_settings().face_lab_dir)
    if not p.is_absolute():
        p = Path(__file__).resolve().parents[2] / p  # relative to backend/
    return p


def _session_dir(sid: str) -> Path:
    safe = "".join(c for c in sid if c.isalnum() or c in "-_")
    return root() / safe


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _thumbnail(image_bytes: bytes, box: list[int] | None, accepted: bool) -> bytes | None:
    try:
        import cv2
        import numpy as np

        frame = cv2.imdecode(np.frombuffer(image_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            return None
        h, w = frame.shape[:2]
        if box:
            x, y, bw, bh = box
            colour = (90, 200, 120) if accepted else (60, 90, 230)  # BGR: green kept, red dropped
            cv2.rectangle(frame, (x, y), (x + bw, y + bh), colour, max(2, w // 200))
        scale = THUMB_WIDTH / float(w)
        thumb = cv2.resize(frame, (THUMB_WIDTH, max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".jpg", thumb, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
        return buf.tobytes() if ok else None
    except Exception:  # noqa: BLE001 - the Lab must never break a live session
        log.exception("face lab thumbnail failed")
        return None


def _checks(q: dict) -> list[dict]:
    """The quality gates in the order the model applies them, with pass/fail against each threshold."""
    out = []
    if "brightness" in q:
        out.append({"name": "Brightness", "value": q["brightness"], "min": MIN_BRIGHTNESS,
                    "passed": q["brightness"] >= MIN_BRIGHTNESS, "unit": "mean grey level, 0-255"})
    if "faces_detected" in q:
        out.append({"name": "Face found", "value": q["faces_detected"], "min": 1,
                    "passed": q["faces_detected"] >= 1, "unit": "faces (OpenCV Haar cascade)"})
    if "face_px" in q:
        out.append({"name": "Face size", "value": q["face_px"], "min": MIN_FACE_PX,
                    "passed": q["face_px"] >= MIN_FACE_PX, "unit": "pixels (shorter side)"})
    if "sharpness" in q:
        out.append({"name": "Sharpness", "value": q["sharpness"], "min": MIN_SHARPNESS,
                    "passed": q["sharpness"] >= MIN_SHARPNESS, "unit": "variance of Laplacian"})
    return out


def record_frame(sid: str, image_bytes: bytes, result: FaceResult) -> None:
    if not enabled():
        return
    try:
        with _lock:
            d = _session_dir(sid)
            d.mkdir(parents=True, exist_ok=True)
            n = sum(1 for _ in (d / "frames.jsonl").open()) if (d / "frames.jsonl").exists() else 0
            index = n + 1
            accepted = result.status == "ok"
            thumb = _thumbnail(image_bytes, result.face_box, accepted)
            if thumb:
                (d / f"{index:04d}.jpg").write_bytes(thumb)
            shared = project_shared(result.probabilities)[0] if result.probabilities else None
            row = {
                "index": index, "at": _now(), "status": result.status, "accepted": accepted,
                "reason": None if accepted else (result.message or result.status),
                "quality": result.quality, "checks": _checks(result.quality or {}),
                "face_box": result.face_box, "raw_probabilities": result.raw_probabilities,
                "probabilities": result.probabilities, "confidence": result.confidence,
                "shared_probabilities": {k: round(v, 4) for k, v in shared.items()} if shared else None,
                "thumbnail": f"{index:04d}.jpg" if thumb else None,
            }
            with (d / "frames.jsonl").open("a") as fh:
                fh.write(json.dumps(row) + "\n")
    except Exception:  # noqa: BLE001
        log.exception("face lab record failed")


def _frames(sid: str) -> list[dict]:
    f = _session_dir(sid) / "frames.jsonl"
    if not f.exists():
        return []
    return [json.loads(line) for line in f.read_text().splitlines() if line.strip()]


def finish_session(sid: str, consolidated: dict, started_at: str | None, user_name: str | None) -> None:
    """Called when a session is saved: write the step-by-step aggregation for the Lab."""
    if not enabled():
        return
    try:
        with _lock:
            frames = _frames(sid)
            if not frames:
                return
            usable = [f for f in frames if f["accepted"] and f.get("probabilities")]
            agg = aggregate_face([{"status": f["status"], "probabilities": f["probabilities"],
                                   "confidence": f["confidence"]} for f in frames])
            total_w = sum(float(f["confidence"] or 0) for f in usable)
            labels = sorted({k for f in usable for k in f["probabilities"]})
            steps = [{"index": f["index"], "weight": f["confidence"],
                      "weight_share": round(float(f["confidence"]) / total_w, 4) if total_w else None,
                      "probabilities": f["probabilities"]} for f in usable]
            shared, outside = project_shared(agg["probabilities"]) if agg.get("status") == "ok" else ({}, 0.0)
            drop_reasons: dict[str, int] = {}
            for f in frames:
                if not f["accepted"]:
                    drop_reasons[f["reason"]] = drop_reasons.get(f["reason"], 0) + 1
            summary = {
                "session_id": sid, "saved_at": _now(), "started_at": started_at, "user": user_name,
                "frames_received": len(frames), "frames_used": len(usable),
                "frames_dropped": len(frames) - len(usable), "drop_reasons": drop_reasons,
                "thresholds": THRESHOLDS, "labels": labels,
                "aggregation": {"method": "confidence-weighted average of usable frames",
                                "total_weight": round(total_w, 4), "steps": steps, "result": agg},
                "shared": {"labels": SHARED, "probabilities": {k: round(v, 4) for k, v in shared.items()},
                           "mass_outside_shared": round(outside, 4),
                           "dominant": max(shared, key=shared.get) if shared else None},
                "face_in_fusion": (consolidated.get("fusion") or {}).get("weights", {}).get("face"),
                "strain": consolidated.get("strain"),
            }
            (_session_dir(sid) / "summary.json").write_text(json.dumps(summary, indent=1))
    except Exception:  # noqa: BLE001
        log.exception("face lab finish failed")


def discard_session(sid: str) -> None:
    d = _session_dir(sid)
    if d.exists():
        shutil.rmtree(d, ignore_errors=True)


def saved_sessions() -> list[dict]:
    if not root().exists():
        return []
    out = []
    for d in root().iterdir():
        s = d / "summary.json"
        if s.exists():
            data = json.loads(s.read_text())
            out.append({k: data.get(k) for k in ("session_id", "saved_at", "started_at", "user", "frames_received",
                                                 "frames_used", "frames_dropped")} |
                       {"dominant": (data.get("shared") or {}).get("dominant")})
    return sorted(out, key=lambda r: r["saved_at"] or "", reverse=True)


def session_detail(sid: str) -> dict | None:
    s = _session_dir(sid) / "summary.json"
    if not s.exists():
        return None
    return {"summary": json.loads(s.read_text()), "frames": _frames(sid)}


def thumbnail_path(sid: str, name: str) -> Path | None:
    if not name.endswith(".jpg") or "/" in name or ".." in name:
        return None
    p = _session_dir(sid) / name
    return p if p.exists() else None


def delete_all() -> int:
    if not root().exists():
        return 0
    n = sum(1 for d in root().iterdir() if d.is_dir())
    shutil.rmtree(root(), ignore_errors=True)
    return n
