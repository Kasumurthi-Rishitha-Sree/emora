import io

import cv2
import numpy as np
import pytest

from app.core.config import get_settings
from app.services.face_model import FaceResult
from tests.test_assessment import HAPPY, ScriptedFace, face_override  # noqa: F401 - fixture

SAD = {"angry": 0.05, "disgust": 0.0, "fear": 0.05, "happy": 0.0, "neutral": 0.2, "sad": 0.7, "surprise": 0.0}


def _jpeg() -> bytes:
    img = np.full((240, 320, 3), 120, dtype=np.uint8)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return buf.tobytes()


@pytest.fixture
def lab(tmp_path, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "face_lab", True)
    monkeypatch.setattr(s, "face_lab_dir", str(tmp_path / "lab"))
    return tmp_path / "lab"


def _frames(client, auth, sid, n):
    for _ in range(n):
        client.post(f"/api/assessments/{sid}/face-frame", headers=auth, files={"image": ("f.jpg", io.BytesIO(_jpeg()))})


def test_face_lab_is_off_by_default(client, auth, face_override):
    assert client.get("/face-lab").status_code == 404
    assert client.get("/face-lab/api/sessions").status_code == 404
    assert client.get("/api/assessments/models", headers=auth).json()["face_lab"] is False


def test_face_lab_records_every_frame_and_the_calculation(client, auth, face_override, lab):
    face_override(ScriptedFace([
        FaceResult("ok", probabilities=HAPPY, confidence=0.8, quality={"brightness": 120.0, "faces_detected": 1,
                                                                        "face_px": 150, "sharpness": 80.0},
                   raw_probabilities=HAPPY, face_box=[50, 40, 150, 150]),
        FaceResult("low_quality", quality={"brightness": 22.0}, message="Too dark to see your face clearly."),
        FaceResult("ok", probabilities=SAD, confidence=0.7, quality={"brightness": 110.0, "faces_detected": 1,
                                                                      "face_px": 140, "sharpness": 60.0},
                   raw_probabilities=SAD, face_box=[60, 40, 140, 140]),
        FaceResult("low_quality", quality={"brightness": 100.0, "faces_detected": 1, "face_px": 120, "sharpness": 4.0},
                   message="Image is too blurry.", face_box=[60, 40, 120, 120]),
    ]))
    assert client.get("/api/assessments/models", headers=auth).json()["face_lab"] is True
    sid = client.post("/api/assessments", headers=auth).json()["id"]
    _frames(client, auth, sid, 4)
    assert client.get("/face-lab/api/sessions").json()["items"] == []  # nothing shown until the session is saved
    client.post(f"/api/assessments/{sid}/complete", headers=auth)

    items = client.get("/face-lab/api/sessions").json()["items"]
    assert len(items) == 1 and items[0]["frames_received"] == 4 and items[0]["frames_used"] == 2
    d = client.get(f"/face-lab/api/sessions/{sid}").json()
    frames, summary = d["frames"], d["summary"]
    assert [f["accepted"] for f in frames] == [True, False, True, False]
    assert frames[1]["reason"] == "Too dark to see your face clearly."
    assert frames[1]["checks"] == [{"name": "Brightness", "value": 22.0, "min": 40.0, "passed": False,
                                    "unit": "mean grey level, 0-255"}]
    assert [c["passed"] for c in frames[3]["checks"]] == [True, True, True, False]  # failed only on sharpness
    assert summary["drop_reasons"] == {"Too dark to see your face clearly.": 1, "Image is too blurry.": 1}
    steps = summary["aggregation"]["steps"]
    assert [s["index"] for s in steps] == [1, 3] and summary["aggregation"]["total_weight"] == 1.5
    # confidence-weighted average: happy = (0.8*0.8 + 0.7*0.0) / 1.5
    assert summary["aggregation"]["result"]["probabilities"]["happy"] == round(0.64 / 1.5, 4)
    assert summary["shared"]["dominant"] in ("happy", "sad") and abs(sum(summary["shared"]["probabilities"].values()) - 1) < 0.01
    # thumbnails with the face box drawn are served for the frames
    img = client.get(f"/face-lab/api/frames/{sid}/{frames[0]['thumbnail']}")
    assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg"
    assert client.get(f"/face-lab/api/frames/{sid}/..%2Fsecret.jpg").status_code == 404
    page = client.get("/face-lab")
    assert page.status_code == 200 and "Face Analysis Lab" in page.text

    assert client.request("DELETE", "/face-lab/api/data").json()["deleted_sessions"] == 1
    assert client.get("/face-lab/api/sessions").json()["items"] == []


def test_discarded_session_leaves_nothing_in_the_lab(client, auth, face_override, lab):
    face_override(ScriptedFace([FaceResult("ok", probabilities=HAPPY, confidence=0.9, quality={"brightness": 100.0},
                                           raw_probabilities=HAPPY, face_box=[10, 10, 100, 100])]))
    sid = client.post("/api/assessments", headers=auth).json()["id"]
    _frames(client, auth, sid, 1)
    assert (lab / sid).exists()
    client.delete(f"/api/assessments/{sid}", headers=auth)
    assert not (lab / sid).exists()
