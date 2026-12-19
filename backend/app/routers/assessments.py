import os
import tempfile
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import APIError, not_found
from app.core.ratelimit import limiter
from app.core.timeutil import iso
from app.db import get_db
from app.deps import get_current_user
from app.models import AssessmentSession, ModalityPrediction, User, utcnow
from app.services import face_lab
from app.services.face_model import FaceExpressionModel, get_face_model
from app.services.fusion import FUSION_VERSION, aggregate_face, describe, fuse
from app.services.model_registry import VOICE_UNAVAILABLE, voice_slot
from app.services import strain as strain_svc
from app.services import wellbeing
from app.services.gemini import GeminiError, GeminiService, get_chat_gemini_service
from app.services.safety import safety_payload, screen
from app.services.text_emotion import MIN_WORDS, TEXT_EMOTION_VERSION, classify
from app.services.transcription import Transcriber, get_transcriber

router = APIRouter(prefix="/api/assessments", tags=["assessments"])

MAX_IMAGE_BYTES = 2 * 1024 * 1024
MAX_AUDIO_BYTES = 10 * 1024 * 1024


def _pred_out(p: ModalityPrediction) -> dict:
    return {"id": p.id, "modality": p.modality, "status": p.status, "probabilities": p.probabilities,
            "confidence": p.confidence, "quality": p.quality, "transcript": p.transcript,
            "model_version": p.model_version, "message": p.message, "created_at": iso(p.created_at)}


def _session_out(s: AssessmentSession, include_frames: bool = False) -> dict:
    preds = s.predictions
    out = {"id": s.id, "status": s.status, "assessment_version": s.assessment_version,
           "started_at": iso(s.started_at), "completed_at": iso(s.completed_at),
           "consolidated": s.consolidated,
           "audio_results": [_pred_out(p) for p in preds if p.modality in ("voice", "speech")],
           "face_frames": sum(1 for p in preds if p.modality == "face")}
    if include_frames:
        out["face_results"] = [_pred_out(p) for p in preds if p.modality == "face"]
    return out


def _get_session(db: Session, user: User, sid: str) -> AssessmentSession:
    s = db.get(AssessmentSession, sid)
    if not s or s.user_id != user.id:
        raise not_found("Assessment")
    return s


def _require_active(s: AssessmentSession) -> None:
    if s.status != "active":
        raise APIError(409, "assessment_closed", "This assessment is already completed. Start a new one.")


def model_statuses(face: FaceExpressionModel, transcriber: Transcriber) -> dict:
    return {
        "face": {"available": face.available, "version": face.version,
                 "message": "ready" if face.available else face.unavailable_reason},
        "voice": voice_slot.status().as_dict(),
        "face_lab": face_lab.enabled(),
        # browser mode: the page loads the same ViT model (ONNX) and sends only the numbers
        "face_in_browser": bool(get_settings().face_in_browser and not face_lab.enabled()),
        "speech": {"available": transcriber.available, "version": transcriber.version,
                   "message": "ready" if transcriber.available else transcriber.unavailable_reason},
    }


@router.get("/models")
def models(face: FaceExpressionModel = Depends(get_face_model), transcriber: Transcriber = Depends(get_transcriber),
           _: User = Depends(get_current_user)):
    return model_statuses(face, transcriber)


@router.post("", status_code=201)
def start(user: User = Depends(get_current_user), db: Session = Depends(get_db),
          face: FaceExpressionModel = Depends(get_face_model), transcriber: Transcriber = Depends(get_transcriber)):
    s = AssessmentSession(user_id=user.id, assessment_version=FUSION_VERSION)
    db.add(s)
    db.commit()
    return {**_session_out(s), "models": model_statuses(face, transcriber)}


@router.get("")
def history(limit: int = Query(20, ge=1, le=100), user: User = Depends(get_current_user),
            db: Session = Depends(get_db)):
    rows = db.scalars(select(AssessmentSession).where(AssessmentSession.user_id == user.id)
                      .order_by(AssessmentSession.started_at.desc()).limit(limit)).all()
    return {"items": [_session_out(s) for s in rows]}


@router.get("/{sid}")
def get_one(sid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _session_out(_get_session(db, user, sid), include_frames=True)


@router.post("/{sid}/face-frame")
def face_frame(sid: str, image: UploadFile = File(...), user: User = Depends(get_current_user),
               db: Session = Depends(get_db), face: FaceExpressionModel = Depends(get_face_model)):
    s = _get_session(db, user, sid)
    _require_active(s)
    limiter.check(f"frame:{sid}", limit=90, window_seconds=60)
    data = image.file.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise APIError(413, "image_too_large", "Camera frame is too large.")
    if not data:
        raise APIError(422, "empty_image", "No image data received.")
    r = face.predict(data)
    if r.status != "unavailable":
        face_lab.record_frame(s.id, data, r)  # no-op unless FACE_LAB=true
    if r.status == "unavailable":
        # nothing to store per frame; the model simply is not there
        return {"status": "unavailable", "message": r.message}
    p = ModalityPrediction(session_id=s.id, user_id=user.id, modality="face", status=r.status,
                           probabilities=r.probabilities, confidence=r.confidence, quality=r.quality,
                           model_version=face.version, message=r.message)
    db.add(p)
    db.commit()
    return _pred_out(p)


def _crisis(db: Session, user: User, flag: str | None, background: BackgroundTasks) -> dict | None:
    alert = wellbeing.maybe_crisis_auto(db, user, flag, "live_session") if flag else None
    if not alert:
        return None
    background.add_task(wellbeing.deliver, alert.id)
    return wellbeing.alert_out(alert)


FACE_QUALITY_KEYS = ("brightness", "faces_detected", "face_px", "sharpness")


class FaceResultIn(BaseModel):
    """One camera frame analysed in the browser: only numbers, never the image."""
    status: Literal["ok", "no_face", "low_quality", "error"]
    probabilities: dict[str, float] | None = None
    quality: dict[str, float] = Field(default_factory=dict)
    message: str | None = Field(None, max_length=200)
    model_version: str = Field("vit-face-expression-onnx-browser", max_length=60)


@router.post("/{sid}/face-result")
def face_result(sid: str, body: FaceResultIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.services.face_model import LABEL_MAP

    s = _get_session(db, user, sid)
    _require_active(s)
    limiter.check(f"frame:{sid}", limit=90, window_seconds=60)
    probs = None
    if body.status == "ok":
        if not body.probabilities:
            raise APIError(422, "missing_probabilities", "An ok frame needs emotion probabilities.")
        merged: dict[str, float] = {}
        for label, p in body.probabilities.items():
            if not 0 <= p <= 1:
                raise APIError(422, "bad_probability", "Probabilities must be between 0 and 1.")
            key = LABEL_MAP.get(label.lower(), label.lower())
            merged[key] = merged.get(key, 0.0) + float(p)
        total = sum(merged.values()) or 1.0
        probs = {k: round(v / total, 4) for k, v in merged.items()}
    quality = {k: round(float(v), 1) for k, v in body.quality.items() if k in FACE_QUALITY_KEYS}
    quality["analysed_in"] = "browser"
    p = ModalityPrediction(session_id=s.id, user_id=user.id, modality="face", status=body.status,
                           probabilities=probs, confidence=round(max(probs.values()), 4) if probs else None,
                           quality=quality, model_version=body.model_version, message=body.message)
    db.add(p)
    db.commit()
    return _pred_out(p)


class TextIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


@router.post("/{sid}/text")
def text_utterance(sid: str, body: TextIn, background: BackgroundTasks, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db), gemini: GeminiService = Depends(get_chat_gemini_service)):
    """One thing the person said during a live session -> speech-text emotion (the 'text' modality)."""
    s = _get_session(db, user, sid)
    _require_active(s)
    limiter.check(f"text:{user.id}", limit=60, window_seconds=600)
    text = body.text.strip()
    flag = screen(text)
    if len(text.split()) < MIN_WORDS:
        p = ModalityPrediction(session_id=s.id, user_id=user.id, modality="text", status="too_short",
                               message="Too short to rate.", model_version=TEXT_EMOTION_VERSION)
    else:
        try:
            probs, used = classify(gemini, text)
            p = ModalityPrediction(session_id=s.id, user_id=user.id, modality="text", status="ok", probabilities=probs,
                                   confidence=max(probs.values()), model_version=f"{TEXT_EMOTION_VERSION}/{used}")
        except GeminiError as exc:
            p = ModalityPrediction(session_id=s.id, user_id=user.id, modality="text", status="error",
                                   message=f"Speech-text emotion unavailable ({exc.code}).",
                                   model_version=TEXT_EMOTION_VERSION)
    db.add(p)
    db.commit()
    return {"text": _pred_out(p), "safety": safety_payload(flag), "crisis_alert": _crisis(db, user, flag, background)}


@router.get("/{sid}/strain")
def live_strain(sid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Live emotional strain ESTIMATE from the last 90 s of face, voice and speech-text signals."""
    from app.services import personal

    s = _get_session(db, user, sid)
    past = personal.history(db, user.id, s.id)
    out = strain_svc.live(s.predictions, signals=personal.signal_factors(past))
    out["comparison"] = personal.compare(out.get("score"), personal.baseline(past))
    return out


@router.delete("/{sid}", status_code=204)
def discard(sid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """'Discard' at the end of a live session: deletes the session and everything recorded in it."""
    db.delete(_get_session(db, user, sid))
    db.commit()
    face_lab.discard_session(sid)


@router.post("/{sid}/audio")
def audio(sid: str, background: BackgroundTasks, audio: UploadFile = File(...),
          transcribe: bool = Query(True, description="false for live-session speech segments (already transcribed)"),
          user: User = Depends(get_current_user), db: Session = Depends(get_db),
          transcriber: Transcriber = Depends(get_transcriber)):
    s = _get_session(db, user, sid)
    _require_active(s)
    limiter.check(f"audio:{user.id}", limit=120, window_seconds=600)
    data = audio.file.read(MAX_AUDIO_BYTES + 1)
    if len(data) > MAX_AUDIO_BYTES:
        raise APIError(413, "audio_too_large", "Recording is too large (max 10 MB).")
    if len(data) < 1000:
        raise APIError(422, "audio_too_short", "Recording is empty or too short.")
    suffix = ".wav" if (audio.content_type or "").endswith("wav") or (audio.filename or "").endswith(".wav") else ".webm"
    fd, path = tempfile.mkstemp(suffix=suffix)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        # Voice emotion: independent model slot. No model -> explicit "not available", never a guess.
        adapter = voice_slot.get()
        if adapter is None:
            voice = ModalityPrediction(session_id=s.id, user_id=user.id, modality="voice", status="unavailable",
                                       message=VOICE_UNAVAILABLE)
        else:
            try:
                probs = adapter.predict(path)
                total = sum(probs.values()) or 1.0
                probs = {k: round(float(v) / total, 4) for k, v in probs.items()}
                voice = ModalityPrediction(session_id=s.id, user_id=user.id, modality="voice", status="ok",
                                           probabilities=probs, confidence=max(probs.values()),
                                           quality={"source": "voice_adapter"},
                                           model_version=f"{getattr(adapter, 'name', 'voice')}-{getattr(adapter, 'version', '?')}")
            except Exception as exc:  # noqa: BLE001
                if type(exc).__name__ == "VoiceQualityError":  # unusable recording, not a model failure
                    voice = ModalityPrediction(session_id=s.id, user_id=user.id, modality="voice",
                                               status="low_quality", message=str(exc)[:300])
                else:
                    voice = ModalityPrediction(session_id=s.id, user_id=user.id, modality="voice", status="error",
                                               message="Voice emotion inference failed.")
        # Speech-to-text: independent of the voice model. Skipped for live segments (the browser transcribes).
        speech = None
        if transcribe:
            t = transcriber.transcribe(path)
            speech = ModalityPrediction(session_id=s.id, user_id=user.id, modality="speech", status=t.status,
                                        transcript=t.text, model_version=transcriber.version, message=t.message)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
    db.add_all([x for x in (voice, speech) if x is not None])
    db.commit()
    flag = screen(speech.transcript or "") if speech else None
    return {"voice": _pred_out(voice), "speech": _pred_out(speech) if speech else None,
            "safety": safety_payload(flag), "crisis_alert": _crisis(db, user, flag, background)}


@router.post("/{sid}/complete")
def complete(sid: str, background: BackgroundTasks, user: User = Depends(get_current_user),
             db: Session = Depends(get_db)):
    s = _get_session(db, user, sid)
    _require_active(s)
    preds = s.predictions
    face_frames = [{"status": p.status, "probabilities": p.probabilities, "confidence": p.confidence}
                   for p in preds if p.modality == "face"]
    face_agg = aggregate_face(face_frames)
    voices = [p for p in preds if p.modality == "voice"]
    ok_voices = [p for p in voices if p.status == "ok" and p.probabilities]
    if ok_voices:
        acc: dict[str, float] = {}
        for p in ok_voices:
            for k, v in p.probabilities.items():
                acc[k] = acc.get(k, 0.0) + v / len(ok_voices)
        voice_agg = {"status": "ok", "probabilities": {k: round(v, 4) for k, v in acc.items()},
                     "confidence": round(sum(p.confidence or 0 for p in ok_voices) / len(ok_voices), 4),
                     "quality": 1.0, "recordings": len(ok_voices)}
    else:
        voice_agg = {"status": "unavailable" if not voices or all(p.status == "unavailable" for p in voices)
                     else "error", "message": VOICE_UNAVAILABLE if voice_slot.get() is None
                     else "no usable voice predictions", "recordings": len(voices)}
    speeches = [p for p in preds if p.modality == "speech"]
    transcripts = [p.transcript for p in speeches if p.status == "ok" and p.transcript]
    if transcripts:
        speech_agg = {"status": "transcribed", "transcript": " ".join(transcripts),
                      "message": "speech transcribed; spoken words are not scored for emotion in this version"}
    elif not speeches and any(p.modality == "text" for p in preds):
        # Live sessions: the browser transcribes speech and the words are rated under "text",
        # so there is no separate server transcript, and nothing is missing.
        speech_agg = {"status": "browser", "message": "speech was transcribed in your browser and rated under text"}
    else:
        speech_agg = {"status": speeches[-1].status if speeches else "not_provided",
                      "message": (speeches[-1].message if speeches else "no recording")}
    mods = strain_svc.modalities_from(preds)
    text_agg = mods["text"] if any(p.modality == "text" for p in preds) else \
        {"status": "not_provided", "message": "no live speech was rated for emotion"}
    from app.services import personal

    per = personal.personalise(db, user.id, {"face": face_agg, "voice": voice_agg, "text": text_agg}, s.id)
    fused = fuse({"face": face_agg, "voice": voice_agg, "text": text_agg}, per["factors"])
    session_strain = strain_svc.compute(preds, per["factors"])
    per["comparison"] = personal.compare(session_strain.get("score"), per["baseline"])
    available = [m for m, agg in (("face", face_agg), ("voice", voice_agg), ("text", text_agg))
                 if agg.get("status") == "ok"]
    if transcripts:
        available.append("speech")
    # "speech" is only a separate input when a recording was sent for server transcription.
    checked = ("face", "voice", "text", "speech") if speeches else ("face", "voice", "text")
    missing = [m for m in checked if m not in available]
    consolidated = {
        "assessment_version": FUSION_VERSION,
        "modalities": {"face": face_agg, "voice": voice_agg, "text": text_agg, "speech": speech_agg},
        "strain": session_strain,
        "personal": per,
        "available_modalities": available,
        "missing_modalities": missing,
        "fusion": fused,
        "summary": describe(fused, {}),
        "source": "rule_based_fusion",
        "disclaimer": "Rule-based baseline; not a validated measurement or a diagnosis.",
    }
    s.consolidated = consolidated
    s.status = "completed"
    s.completed_at = utcnow()
    db.commit()
    face_lab.finish_session(s.id, consolidated, iso(s.started_at), user.display_name)
    from app.services import gamification

    gamification.award_event(db, user, "session", s.id)
    db.commit()
    checkin = wellbeing.maybe_strain_checkin(db, user)
    if checkin:
        background.add_task(wellbeing.deliver, checkin.id)
    return {**_session_out(s), "strain_checkin": wellbeing.alert_out(checkin) if checkin else None}
