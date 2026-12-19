import io

import cv2
import numpy as np
import pytest

from app.services import face_model as fm
from app.services import transcription as tr
from app.services.face_model import FaceExpressionModel, FaceResult
from app.services.fusion import aggregate_face, fuse
from app.services.model_registry import VOICE_UNAVAILABLE, voice_slot
from app.services.transcription import Transcriber


def _jpeg(img) -> bytes:
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return buf.tobytes()


class ScriptedFace:
    """Fake face model returning scripted results (the real ViT can't be downloaded in CI)."""

    available = True
    version = "fake-vit"
    unavailable_reason = None

    def __init__(self, results):
        self.results = list(results)

    def predict(self, data):
        return self.results.pop(0)


@pytest.fixture
def face_override():
    def set_(model):
        fm.set_face_model(model)
    yield set_
    fm.set_face_model(None)


@pytest.fixture
def stt_override():
    def set_(t):
        tr.set_transcriber(t)
    yield set_
    tr.set_transcriber(None)


HAPPY = {"angry": 0.02, "disgust": 0.01, "fear": 0.02, "happy": 0.8, "neutral": 0.1, "sad": 0.03, "surprise": 0.02}


def test_real_face_model_quality_gates():
    m = FaceExpressionModel(classifier=lambda img: HAPPY, version="fake")
    assert m.predict(b"not an image").status == "invalid_image"
    assert m.predict(_jpeg(np.zeros((240, 320, 3), np.uint8))).status == "low_quality"  # too dark
    blank = np.full((240, 320, 3), 180, np.uint8)
    r = m.predict(_jpeg(blank))
    assert r.status == "no_face" and r.probabilities is None  # absent face is NOT neutral


def test_face_model_unavailable_when_disabled():
    m = FaceExpressionModel()
    r = m.predict(b"x")
    assert r.status == "unavailable" and "disabled" in r.message


def test_fusion_rules():
    face = aggregate_face([{"status": "ok", "probabilities": HAPPY, "confidence": 0.8},
                           {"status": "no_face"}, {"status": "ok", "probabilities": HAPPY, "confidence": 0.8}])
    assert face["frames_used"] == 2 and face["quality"] == pytest.approx(2 / 3, abs=1e-3)
    out = fuse({"face": face, "voice": {"status": "unavailable", "message": VOICE_UNAVAILABLE}})
    assert out["used_modalities"] == ["face"] and out["dominant"] == "happy"
    assert out["excluded_modalities"]["voice"] == VOICE_UNAVAILABLE
    assert out["overall_reliability"] != "high"  # one modality can never be high
    assert sum(out["probabilities"].values()) == pytest.approx(1.0, abs=1e-3)
    # weak face evidence is excluded rather than trusted
    weak = aggregate_face([{"status": "ok", "probabilities": HAPPY, "confidence": 0.3}] + [{"status": "no_face"}] * 9)
    assert fuse({"face": weak})["status"] == "insufficient_data"
    assert aggregate_face([])["status"] == "unavailable"


def test_session_with_face_only_voice_unavailable(client, auth, face_override, stt_override):
    ok = FaceResult("ok", probabilities=HAPPY, confidence=0.8, quality={"brightness": 120})
    face_override(ScriptedFace([ok, FaceResult("no_face", quality={}, message="No face detected in the frame."), ok]))
    stt_override(Transcriber(fn=lambda p: ("I am feeling okay today", "en"), version="fake-whisper"))
    s = client.post("/api/assessments", headers=auth).json()
    assert s["models"]["voice"]["available"] is False and s["models"]["voice"]["message"] == VOICE_UNAVAILABLE
    sid = s["id"]
    for _ in range(3):
        r = client.post(f"/api/assessments/{sid}/face-frame", headers=auth,
                        files={"image": ("f.jpg", io.BytesIO(b"jpegbytes"), "image/jpeg")})
        assert r.status_code == 200
    a = client.post(f"/api/assessments/{sid}/audio", headers=auth,
                    files={"audio": ("r.wav", io.BytesIO(b"R" * 5000), "audio/wav")}).json()
    assert a["voice"]["status"] == "unavailable" and a["voice"]["probabilities"] is None
    assert a["speech"]["transcript"] == "I am feeling okay today"
    done = client.post(f"/api/assessments/{sid}/complete", headers=auth).json()
    c = done["consolidated"]
    assert c["available_modalities"] == ["face", "speech"] and c["missing_modalities"] == ["voice", "text"]
    assert c["modalities"]["voice"]["message"] == VOICE_UNAVAILABLE
    assert c["fusion"]["dominant"] == "happy" and c["modalities"]["face"]["frames_used"] == 2
    assert "not a measure of how you feel" in c["summary"]
    # stored and retrievable, closed for new input
    assert client.get(f"/api/assessments/{sid}", headers=auth).json()["status"] == "completed"
    assert client.post(f"/api/assessments/{sid}/complete", headers=auth).status_code == 409


def test_camera_unavailable_other_modalities_continue(client, auth, face_override, stt_override):
    face_override(FaceExpressionModel())  # disabled in tests -> unavailable
    stt_override(Transcriber(fn=lambda p: ("hello", "en"), version="fake"))
    sid = client.post("/api/assessments", headers=auth).json()["id"]
    # no frames at all (camera permission denied in the browser)
    client.post(f"/api/assessments/{sid}/audio", headers=auth, files={"audio": ("r.wav", io.BytesIO(b"R" * 5000))})
    c = client.post(f"/api/assessments/{sid}/complete", headers=auth).json()["consolidated"]
    assert c["modalities"]["face"]["status"] == "unavailable"
    assert c["fusion"]["status"] == "insufficient_data" and c["available_modalities"] == ["speech"]


def test_transcription_failure_preserves_face(client, auth, face_override, stt_override):
    face_override(ScriptedFace([FaceResult("ok", probabilities=HAPPY, confidence=0.9, quality={})]))

    def boom(p):
        raise RuntimeError("decoder")
    stt_override(Transcriber(fn=boom, version="fake"))
    sid = client.post("/api/assessments", headers=auth).json()["id"]
    client.post(f"/api/assessments/{sid}/face-frame", headers=auth, files={"image": ("f.jpg", io.BytesIO(b"x"))})
    a = client.post(f"/api/assessments/{sid}/audio", headers=auth, files={"audio": ("r.wav", io.BytesIO(b"R" * 5000))})
    assert a.json()["speech"]["status"] == "error"
    c = client.post(f"/api/assessments/{sid}/complete", headers=auth).json()["consolidated"]
    assert c["fusion"]["dominant"] == "happy" and "speech" in c["missing_modalities"]


def test_voice_adapter_plugs_in_without_pipeline_changes(client, auth, face_override, stt_override):
    class VoiceModel:
        name, version, labels = "voice-mlp", "test", ["angry", "fear", "happy", "neutral", "sad"]

        def predict(self, path):
            return {"angry": 0.1, "fear": 0.1, "happy": 0.1, "neutral": 0.1, "sad": 0.6}
    voice_slot.override = VoiceModel()
    try:
        face_override(FaceExpressionModel())
        stt_override(Transcriber(fn=lambda p: ("", None), version="fake"))
        sid = client.post("/api/assessments", headers=auth).json()["id"]
        client.post(f"/api/assessments/{sid}/audio", headers=auth, files={"audio": ("r.wav", io.BytesIO(b"R" * 5000))})
        c = client.post(f"/api/assessments/{sid}/complete", headers=auth).json()["consolidated"]
        assert c["fusion"]["used_modalities"] == ["voice"] and c["fusion"]["dominant"] == "sad"
    finally:
        voice_slot.override = None


def test_assessment_cross_user(client, auth, face_override):
    from tests.conftest import register
    face_override(FaceExpressionModel())
    sid = client.post("/api/assessments", headers=auth).json()["id"]
    h2, _ = register(client)
    assert client.get(f"/api/assessments/{sid}", headers=h2).status_code == 404
    assert client.post(f"/api/assessments/{sid}/complete", headers=h2).status_code == 404


def test_unusable_voice_recording_is_low_quality_not_error(client, auth, face_override, stt_override):
    from app.adapters.voice_mlp import VoiceQualityError

    class Picky:
        name, version = "voice-mlp", "test"

        def predict(self, path):
            raise VoiceQualityError("Recording too short (0.4 s); speak for at least 1 s.")
    voice_slot.override = Picky()
    try:
        face_override(FaceExpressionModel())
        stt_override(Transcriber(fn=lambda p: ("", None), version="fake"))
        sid = client.post("/api/assessments", headers=auth).json()["id"]
        r = client.post(f"/api/assessments/{sid}/audio", headers=auth,
                        files={"audio": ("r.wav", io.BytesIO(b"R" * 5000))}).json()
        assert r["voice"]["status"] == "low_quality" and "too short" in r["voice"]["message"]
        c = client.post(f"/api/assessments/{sid}/complete", headers=auth).json()["consolidated"]
        assert "voice" in c["missing_modalities"]
    finally:
        voice_slot.override = None


def test_browser_face_result_stores_numbers_only(client, auth):
    sid = client.post("/api/assessments", headers=auth).json()["id"]
    models = client.get("/api/assessments/models", headers=auth).json()
    assert models["face_in_browser"] is True
    r = client.post(f"/api/assessments/{sid}/face-result", headers=auth, json={
        "status": "ok", "probabilities": {"happy": 0.6, "neutral": 0.3, "sad": 0.1},
        "quality": {"brightness": 120, "face_px": 140, "sharpness": 55, "secret": 1}})
    body = r.json()
    assert r.status_code == 200 and body["status"] == "ok" and body["confidence"] == 0.6
    r = client.post(f"/api/assessments/{sid}/face-result", headers=auth,
                    json={"status": "low_quality", "quality": {"brightness": 12}, "message": "Too dark"})
    assert r.json()["status"] == "low_quality"
    bad = client.post(f"/api/assessments/{sid}/face-result", headers=auth, json={"status": "ok"})
    assert bad.status_code == 422
    done = client.post(f"/api/assessments/{sid}/complete", headers=auth).json()
    face = done["consolidated"]["modalities"]["face"]
    assert face["status"] == "ok" and face["frames_used"] == 1 and face["frames_received"] == 2
