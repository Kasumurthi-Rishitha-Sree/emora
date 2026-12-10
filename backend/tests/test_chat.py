from app.services.gemini import GeminiError
from tests.conftest import journal_json


def test_chat_roundtrip_and_history(client, auth, gemini_client):
    gemini_client.responses = ["Exams can feel enormous. What part is weighing on you most?"]
    r = client.post("/api/chat", headers=auth, json={"message": "I'm stressed about exams"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["assistant_message"]["content"].startswith("Exams")
    assert body["source"] == "ai_generated" and "breathing" in body["suggested_actions"]
    cid = body["conversation_id"]
    gemini_client.responses = ["I hear you."]
    client.post("/api/chat", headers=auth, json={"message": "Mostly maths", "conversation_id": cid})
    # second call carries the conversation history in order
    roles = [c["role"] for c in gemini_client.calls[1]["contents"]]
    assert roles == ["user", "assistant", "user"]
    conv = client.get(f"/api/chat/conversations/{cid}", headers=auth).json()
    assert [m["role"] for m in conv["messages"]] == ["user", "assistant", "user", "assistant"]


def test_chat_failure_preserves_user_message(client, auth, gemini_client):
    gemini_client.responses = [GeminiError("rate_limited", "x"), GeminiError("rate_limited", "x")]
    r = client.post("/api/chat", headers=auth, json={"message": "hello?"})
    assert r.status_code == 429
    det = r.json()["error"]["details"]
    conv = client.get(f"/api/chat/conversations/{det['conversation_id']}", headers=auth).json()
    assert conv["messages"][0]["content"] == "hello?"
    assert len(conv["messages"]) == 1  # no fake assistant reply


def test_listen_mode_and_context_privacy(client, auth, gemini_client):
    client.post("/api/checkins", headers=auth, json={"emotions": ["anxious"], "intensity": 4})
    e = client.post("/api/journal", headers=auth,
                    json={"title": "Secret", "content": "MY PRIVATE JOURNAL TEXT", "status": "saved"}).json()
    gemini_client.responses = [journal_json(evidence=[])]
    client.post(f"/api/journal/{e['id']}/analyze", headers=auth)
    gemini_client.responses = ["I'm here."]
    r = client.post("/api/chat", headers=auth, json={"message": "just need to vent", "mode": "listen"})
    assert r.json()["context_used"] is True
    system = gemini_client.calls[-1]["system"]
    assert "just listen" in system and "anxious" in system and "overwhelmed" in system
    assert "MY PRIVATE JOURNAL TEXT" not in system  # only emotions/dates are shared, never raw text
    # user can turn context off
    client.patch("/api/users/me", headers=auth, json={"ai_context_enabled": False})
    client.post("/api/chat", headers=auth, json={"message": "ok"})
    assert "CONTEXT (the person" not in gemini_client.calls[-1]["system"]


def test_crisis_message_flags_safety(client, auth, gemini_client):
    gemini_client.responses = ["I'm really glad you told me. Please call 112 or Tele-MANAS on 14416 now."]
    r = client.post("/api/chat", headers=auth, json={"message": "I want to kill myself tonight"})
    body = r.json()
    assert body["safety"]["flag"] == "self_harm"
    assert body["suggested_actions"] == ["crisis_resources", "sos"]
    assert "SAFETY" in gemini_client.calls[-1]["system"]
    # never auto-triggers SOS
    assert client.get("/api/sos/events", headers=auth).json()["items"] == []
