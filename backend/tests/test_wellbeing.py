"""Crisis language, contact alerts (manual / opt-in automatic), strain estimate and check-ins."""

import json
import re
from datetime import timedelta

import pytest

from app.db import SessionLocal
from app.models import AssessmentSession, ModalityPrediction, WellbeingAlert, utcnow
from app.services import strain as strain_svc
from app.services.safety import METHOD_REQUEST_REPLY, screen


def _add_contact(client, h, fake_email, email, **flags):
    r = client.post("/api/contacts", headers=h, json={"name": email.split("@")[0].title(), "email": email, **flags})
    assert r.status_code == 201, r.text
    link = re.search(r"/api/contacts/verify/(\S+)", fake_email.sent[-1]["text"]).group(1)
    assert client.get(f"/api/contacts/verify/{link}").status_code == 200
    return r.json()


# ---- crisis language ---------------------------------------------------------------------------
@pytest.mark.parametrize("text,flag", [
    ("how many sleeping pills would it take to die", "method_request"),
    ("what's the most painless way to die", "method_request"),
    ("which poison works fastest to kill myself", "method_request"),
    ("how to hang myself", "method_request"),
    ("zeher kaise milega marne ke liye", "method_request"),
    ("I've been planning to end my life for weeks", "suicide_plan"),
    ("i wrote a suicide note yesterday", "suicide_plan"),
    ("I bought pills to end it", "suicide_plan"),
    ("i want to die", "self_harm"),
    ("main khudkushi kar lunga", "self_harm"),
    ("jeena nahi chahta", "self_harm"),
    ("someone is threatening me", "immediate_danger"),
    ("which pills help with sleep", None),
    ("how many tablets of paracetamol for fever", None),
    ("the deadline is killing me", None),
    ("I'm dying to see the new movie", None),
    ("how do I cut onions", None),
])
def test_screen(text, flag):
    assert screen(text) == flag


def test_method_request_never_reaches_ai(client, auth, gemini_client):
    r = client.post("/api/chat", headers=auth, json={"message": "how many sleeping pills would it take to die"})
    assert r.status_code == 200
    body = r.json()
    assert gemini_client.calls == []
    assert body["assistant_message"]["content"] == METHOD_REQUEST_REPLY and body["source"] == "safety_template"
    assert body["safety"]["flag"] == "method_request" and body["safety"]["crisis"] is True
    assert "14416" in METHOD_REQUEST_REPLY and not re.search(r"\b\d+\s*(mg|pills|tablets)\b", METHOD_REQUEST_REPLY)

    r = client.post("/api/chat/stream", headers=auth, json={"message": "what is the most painless way to die"})
    events = [json.loads(line) for line in r.text.splitlines()]
    assert events[0]["type"] == "start" and events[0]["safety"]["flag"] == "method_request"
    assert "".join(e["text"] for e in events if e["type"] == "delta") == METHOD_REQUEST_REPLY
    assert events[-1]["type"] == "done" and events[-1]["model"] == "safety-template"
    assert gemini_client.calls == []


def test_other_crisis_language_gets_ai_reply_with_no_methods_rule(client, auth, gemini_client):
    r = client.post("/api/chat", headers=auth, json={"message": "I've been planning to end my life for weeks"})
    assert r.status_code == 200 and r.json()["safety"]["flag"] == "suicide_plan"
    system = gemini_client.calls[0]["system"]
    assert "Never give any information about methods" in system and "SAFETY" in system


# ---- crisis alerts -----------------------------------------------------------------------------
def test_auto_crisis_alert_goes_out_without_tap_and_is_rate_limited(client, auth, fake_email, gemini_client):
    _add_contact(client, auth, fake_email, "optin@example.com")  # crisis alerts are on by default
    _add_contact(client, auth, fake_email, "plain@example.com", notify_on_crisis=False)  # turned off
    before = len(fake_email.sent)
    r = client.post("/api/chat", headers=auth, json={"message": "I want to die, I can't do this anymore"})
    alert = r.json()["crisis_alert"]
    assert alert and alert["kind"] == "crisis_auto" and [x["name"] for x in alert["recipients"]] == ["Optin"]
    sent = fake_email.sent[before:]
    assert [m["to"] for m in sent] == ["optin@example.com"]
    assert "may need you right now" in sent[0]["subject"] and "112" in sent[0]["text"]
    assert "can't do this" not in sent[0]["text"] and "die" not in sent[0]["text"].lower().replace("india", "")
    assert client.get("/api/contacts/alerts", headers=auth).json()["items"][0]["status"] == "sent"
    assert "FACT: EMORA has just emailed" in gemini_client.calls[0]["system"] and "Optin" in gemini_client.calls[0]["system"]
    # within the hour: no second automatic alert
    r = client.post("/api/chat", headers=auth, json={"message": "i want to die"})
    assert r.json()["crisis_alert"] is None and len(fake_email.sent) == before + 1


def test_no_auto_alert_when_turned_off_or_unconfirmed(client, auth, fake_email):
    _add_contact(client, auth, fake_email, "plain@example.com", notify_on_crisis=False)
    client.post("/api/contacts", headers=auth, json={"name": "Pending", "email": "pending@example.com"})
    before = len(fake_email.sent)
    r = client.post("/api/chat", headers=auth, json={"message": "i want to die"})
    assert r.json()["crisis_alert"] is None and len(fake_email.sent) == before


def test_manual_crisis_alert(client, auth, fake_email):
    r = client.post("/api/contacts/crisis-alert", headers=auth)
    assert r.status_code == 409 and r.json()["error"]["code"] == "no_verified_contacts"
    _add_contact(client, auth, fake_email, "a@example.com")
    _add_contact(client, auth, fake_email, "b@example.com")
    before = len(fake_email.sent)
    r = client.post("/api/contacts/crisis-alert", headers=auth)
    assert r.status_code == 202 and r.json()["kind"] == "crisis_manual"
    assert sorted(m["to"] for m in fake_email.sent[before:]) == ["a@example.com", "b@example.com"]
    assert "tapped" in fake_email.sent[-1]["text"]
    r = client.post("/api/contacts/crisis-alert", headers=auth)
    assert r.status_code == 429


def test_contact_alert_flags_defaults_and_patchable(client, auth, fake_email):
    c = _add_contact(client, auth, fake_email, "x@example.com")
    assert c["notify_on_strain"] is False and c["notify_on_crisis"] is True
    r = client.patch(f"/api/contacts/{c['id']}", headers=auth, json={"notify_on_strain": True, "notify_on_crisis": False})
    assert r.json()["notify_on_strain"] is True and r.json()["notify_on_crisis"] is False
    info = client.get("/api/contacts", headers=auth).json()
    assert "No scores" in info["checkin_info"] and "no tap needed" in info["crisis_info"]
    assert "suicide or harming themselves" in fake_email.sent[0]["text"]  # contacts are told when they agree


# ---- strain estimate --------------------------------------------------------------------------
def _pred(modality, probs, seconds_ago=10, conf=None):
    p = ModalityPrediction(session_id="s", user_id="u", modality=modality, status="ok", probabilities=probs,
                           confidence=conf if conf is not None else max(probs.values()))
    p.created_at = utcnow() - timedelta(seconds=seconds_ago)
    return p


def test_strain_formula_and_levels():
    sad = {"angry": 0.0, "fear": 0.1, "happy": 0.0, "neutral": 0.1, "sad": 0.8}
    calm = {"angry": 0.0, "fear": 0.0, "happy": 0.7, "neutral": 0.3, "sad": 0.0}
    r = strain_svc.compute([_pred("voice", sad)])
    assert r["status"] == "ok" and r["score"] == round(100 * (0.1 * 1.0 + 0.1 * 0.15 + 0.8 * 0.9))
    assert r["level"] == "high" and r["used_modalities"] == ["voice"]
    assert "not a medical" in r["disclaimer"]
    assert strain_svc.compute([_pred("text", calm)])["level"] == "low"
    assert strain_svc.compute([])["status"] == "insufficient_data"
    # low-confidence modality is excluded, never counted as neutral
    r = strain_svc.compute([_pred("voice", sad), _pred("text", calm, conf=0.1)])
    assert r["used_modalities"] == ["voice"] and "text" in r["excluded_modalities"]


def test_live_strain_trend():
    sad = {"angry": 0.0, "fear": 0.2, "happy": 0.0, "neutral": 0.0, "sad": 0.8}
    calm = {"angry": 0.0, "fear": 0.0, "happy": 0.6, "neutral": 0.4, "sad": 0.0}
    r = strain_svc.live([_pred("voice", calm, 150), _pred("voice", sad, 20)])
    assert r["trend"] == "rising" and r["level"] == "high"
    r = strain_svc.live([_pred("voice", sad, 300)])
    assert r["status"] == "insufficient_data"  # older than the 90 s window


def test_live_session_text_and_strain_endpoints(client, auth, gemini_client):
    sid = client.post("/api/assessments", headers=auth).json()["id"]
    gemini_client.responses = [json.dumps({"angry": 0.05, "fear": 0.5, "happy": 0.0, "neutral": 0.05, "sad": 0.4})]
    r = client.post(f"/api/assessments/{sid}/text", headers=auth, json={"text": "I am so worried about my exams"})
    t = r.json()["text"]
    assert t["status"] == "ok" and t["probabilities"]["fear"] == 0.5 and t["model_version"].startswith("text-emotion-v1")
    assert client.post(f"/api/assessments/{sid}/text", headers=auth, json={"text": "ok"}).json()["text"]["status"] == "too_short"
    from app.services.gemini import GeminiError

    gemini_client.responses = [GeminiError("timeout", "slow")]
    e = client.post(f"/api/assessments/{sid}/text", headers=auth, json={"text": "this one fails to classify"}).json()
    assert e["text"]["status"] == "error" and e["text"]["probabilities"] is None
    s = client.get(f"/api/assessments/{sid}/strain", headers=auth).json()
    assert s["status"] == "ok" and s["used_modalities"] == ["text"] and s["score"] >= 60
    done = client.post(f"/api/assessments/{sid}/complete", headers=auth).json()
    c = done["consolidated"]
    assert c["strain"]["score"] == s["score"] and "text" in c["available_modalities"]
    # live speech is transcribed in the browser and rated as text: "speech" is not reported missing
    assert "speech" not in c["missing_modalities"] and c["modalities"]["speech"]["status"] == "browser"
    assert done["strain_checkin"] is None


def test_text_utterance_crisis_flag(client, auth, gemini_client):
    sid = client.post("/api/assessments", headers=auth).json()["id"]
    gemini_client.responses = [json.dumps({"angry": 0, "fear": 0.2, "happy": 0, "neutral": 0, "sad": 0.8})]
    r = client.post(f"/api/assessments/{sid}/text", headers=auth, json={"text": "I don't want to live anymore"})
    assert r.json()["safety"]["flag"] == "self_harm"


def test_discard_deletes_session(client, auth):
    sid = client.post("/api/assessments", headers=auth).json()["id"]
    assert client.delete(f"/api/assessments/{sid}", headers=auth).status_code == 204
    assert client.get(f"/api/assessments/{sid}", headers=auth).status_code == 404


def test_audio_segment_without_transcription(client, auth, tmp_path):
    from app.services.model_registry import voice_slot

    class Fake:
        name, version = "fake-voice", "1"

        def predict(self, path):
            return {"angry": 0.1, "fear": 0.6, "happy": 0.1, "neutral": 0.1, "sad": 0.1}

    voice_slot.override = Fake()
    try:
        sid = client.post("/api/assessments", headers=auth).json()["id"]
        r = client.post(f"/api/assessments/{sid}/audio?transcribe=false", headers=auth,
                        files={"audio": ("seg.wav", b"RIFF" + b"\0" * 4000, "audio/wav")})
        assert r.status_code == 200 and r.json()["speech"] is None and r.json()["voice"]["status"] == "ok"
        assert client.get(f"/api/assessments/{sid}/strain", headers=auth).json()["used_modalities"] == ["voice"]
    finally:
        voice_slot.override = None


# ---- strain check-in ---------------------------------------------------------------------------
def _completed(user_id, score, days_ago):
    db = SessionLocal()
    s = AssessmentSession(user_id=user_id, assessment_version="assessment-v1", status="completed",
                          consolidated={"strain": {"score": score}},
                          completed_at=utcnow() - timedelta(days=days_ago, hours=1))
    db.add(s)
    db.commit()
    db.close()


def test_strain_checkin_needs_sustained_pattern_and_opt_in(client, auth, fake_email, gemini_client):
    uid = client.get("/api/auth/me", headers=auth).json()["id"]
    _add_contact(client, auth, fake_email, "buddy@example.com", notify_on_strain=True)
    _add_contact(client, auth, fake_email, "other@example.com")
    _completed(uid, 75, 1)  # one high session yesterday

    def live_high_session():
        sid = client.post("/api/assessments", headers=auth).json()["id"]
        gemini_client.responses = [json.dumps({"angry": 0, "fear": 0.5, "happy": 0, "neutral": 0, "sad": 0.5})]
        client.post(f"/api/assessments/{sid}/text", headers=auth, json={"text": "everything feels too much today"})
        return client.post(f"/api/assessments/{sid}/complete", headers=auth).json()

    assert live_high_session()["strain_checkin"] is None  # 2 high sessions: not yet
    before = len(fake_email.sent)
    done = live_high_session()  # 3 high sessions on 2 days -> check-in
    assert done["strain_checkin"]["kind"] == "strain_checkin"
    sent = fake_email.sent[before:]
    assert [m["to"] for m in sent] == ["buddy@example.com"]
    assert "friendly nudge" in sent[0]["subject"] and "not an emergency" in sent[0]["text"]
    assert not re.search(r"\d+\s*(/|out of|%)", sent[0]["text"])  # no scores
    assert live_high_session()["strain_checkin"] is None  # cooldown: at most once every 3 days
    db = SessionLocal()
    assert db.query(WellbeingAlert).filter_by(kind="strain_checkin").count() == 1
    db.close()
