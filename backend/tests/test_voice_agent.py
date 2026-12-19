from app.core.config import get_settings
from app.services import voice_agent


class _Resp:
    status_code = 200

    def json(self):
        return {"signed_url": "wss://example.test/signed"}


def test_not_configured_by_default(client, auth):
    assert client.get("/api/voice-agent/status", headers=auth).json()["available"] is False
    assert client.post("/api/voice-agent/session", headers=auth).status_code == 503


def test_signed_url_keeps_key_on_server(client, auth, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "elevenlabs_api_key", "secret-key")
    monkeypatch.setattr(s, "elevenlabs_agent_id", "agent_123")
    seen = {}

    def fake_get(url, params=None, headers=None, timeout=None):
        seen.update(url=url, params=params, headers=headers)
        return _Resp()

    monkeypatch.setattr(voice_agent.httpx, "get", fake_get)
    client.patch("/api/users/me", headers=auth, json={"language": "te"})
    r = client.post("/api/voice-agent/session", headers=auth)
    body = r.json()
    assert r.status_code == 200 and body["signed_url"] == "wss://example.test/signed"
    assert body["dynamic_variables"]["language"] == "Telugu" and "overrides" not in body
    assert "secret-key" not in r.text and seen["params"] == {"agent_id": "agent_123"}
    monkeypatch.setattr(s, "elevenlabs_overrides", True)
    body = client.post("/api/voice-agent/session", headers=auth).json()
    assert body["overrides"]["agent"]["language"] == "te" and "14416" in body["overrides"]["agent"]["prompt"]["prompt"]


def test_spoken_turns_are_saved_and_screened(client, auth):
    r = client.post("/api/voice-agent/turn", headers=auth, json={"role": "user", "text": "I feel okay today"})
    cid = r.json()["conversation_id"]
    assert r.json()["safety"] is None
    client.post("/api/voice-agent/turn", headers=auth, json={"role": "agent", "text": "That's good to hear.", "conversation_id": cid})
    r = client.post("/api/voice-agent/turn", headers=auth, json={"role": "user", "text": "నాకు చనిపోవాలని ఉంది", "conversation_id": cid})
    assert r.json()["safety"]["crisis"] is True
    conv = client.get(f"/api/chat/conversations/{cid}", headers=auth).json()
    assert [m["role"] for m in conv["messages"]] == ["user", "assistant", "user"]
