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


def test_chat_failure_preserves_user_message(client, auth, gemini_client, monkeypatch):
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "chat_offline_fallback", False)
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


# ---------------- streaming ----------------
import json as _json  # noqa: E402

from app.main import app as _app  # noqa: E402
from app.services.gemini import GeminiService, get_chat_gemini_service  # noqa: E402


class StreamingFake:
    def __init__(self, plan):
        self.plan = plan  # model -> list of chunks, or an Exception
        self.calls = []

    def generate(self, **kw):
        raise AssertionError("streaming endpoint must not use generate()")

    def stream(self, *, system, contents, temperature, model=None, thinking=None):
        self.calls.append({"model": model, "system": system, "thinking": thinking, "contents": contents})
        item = self.plan[model]
        if isinstance(item, Exception):
            raise item
        for piece in item:
            if isinstance(piece, Exception):
                raise piece
            yield piece


def _events(r):
    return [_json.loads(line) for line in r.text.splitlines() if line.strip()]


def _use(fake, model="main", fallbacks=("backup",)):
    _app.dependency_overrides[get_chat_gemini_service] = lambda: GeminiService(fake, model, list(fallbacks))


def test_stream_reply_arrives_in_pieces_and_is_saved(client, auth):
    fake = StreamingFake({"main": ["Hey, ", "that sounds ", "rough."]})
    _use(fake)
    r = client.post("/api/chat/stream", headers=auth, json={"message": "long day", "voice": True})
    ev = _events(r)
    assert [e["type"] for e in ev] == ["start", "delta", "delta", "delta", "done"]
    assert ev[-1]["assistant_message"]["content"] == "Hey, that sounds rough." and ev[-1]["model"] == "main"
    assert fake.calls[0]["thinking"] == "minimal" and "SPOKEN conversation" in fake.calls[0]["system"]
    conv = client.get(f"/api/chat/conversations/{ev[0]['conversation_id']}", headers=auth).json()
    assert [m["content"] for m in conv["messages"]] == ["long day", "Hey, that sounds rough."]


def test_stream_falls_back_before_first_word(client, auth):
    from app.services.gemini import GeminiError
    busy = GeminiError("upstream_error", "Gemini is busy or temporarily unavailable.")
    fake = StreamingFake({"main": busy, "backup": ["Hi there."]})
    _use(fake)
    ev = _events(client.post("/api/chat/stream", headers=auth, json={"message": "hello"}))
    assert ev[-1]["type"] == "done" and ev[-1]["model"] == "backup"
    assert [c["model"] for c in fake.calls] == ["main", "main", "backup"]


def test_stream_failure_keeps_user_message_and_reports_error(client, auth, monkeypatch):
    from app.core.config import get_settings
    from app.services.gemini import GeminiError
    monkeypatch.setattr(get_settings(), "chat_offline_fallback", False)
    fake = StreamingFake({"main": GeminiError("rate_limited", "x"), "backup": GeminiError("rate_limited", "x")})
    _use(fake)
    ev = _events(client.post("/api/chat/stream", headers=auth, json={"message": "anyone there?"}))
    assert ev[0]["type"] == "start" and ev[-1]["type"] == "error" and ev[-1]["status"] == 429
    conv = client.get(f"/api/chat/conversations/{ev[0]['conversation_id']}", headers=auth).json()
    assert [m["content"] for m in conv["messages"]] == ["anyone there?"]  # no fake assistant reply


def test_stream_requires_auth(client):
    assert client.post("/api/chat/stream", json={"message": "hi"}).status_code == 401


def test_stream_quota_and_timeout_skip_straight_to_next_model(client, auth):
    from app.services.gemini import GeminiError
    fake = StreamingFake({"main": GeminiError("quota_exceeded", "limit"), "slow": GeminiError("timeout", "t"),
                          "lite": ["Here."]})
    _use(fake, model="main", fallbacks=("slow", "lite"))
    ev = _events(client.post("/api/chat/stream", headers=auth, json={"message": "hi"}))
    assert ev[-1]["type"] == "done" and ev[-1]["model"] == "lite"
    assert [c["model"] for c in fake.calls] == ["main", "slow", "lite"]  # no wasted retries


def test_quota_message_is_recognised():
    from app.services.gemini import _map_exception

    class E(Exception):
        code = 429

    assert _map_exception(E("429 RESOURCE_EXHAUSTED. You exceeded your current quota")).code == "quota_exceeded"
    assert _map_exception(E("429 too many requests")).code == "rate_limited"


def test_busy_ai_gets_labelled_standard_reply(client, auth, gemini_client):
    gemini_client.responses = [GeminiError("rate_limited", "x"), GeminiError("rate_limited", "x")]
    r = client.post("/api/chat", headers=auth, json={"message": "exam stress is too much"})
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == "fallback" and body["assistant_message"]["model"] == "offline-fallback"
    assert "breathe" in body["assistant_message"]["content"]


def test_stream_all_models_busy_sends_standard_reply(client, auth):
    from app.services.gemini import GeminiError
    fake = StreamingFake({"main": GeminiError("rate_limited", "x"), "backup": GeminiError("rate_limited", "x")})
    _use(fake)
    ev = _events(client.post("/api/chat/stream", headers=auth, json={"message": "anyone there?"}))
    assert ev[-1]["type"] == "done" and ev[-1]["fallback"] is True and ev[-1]["model"] == "offline-fallback"
    # the standard reply is not fed back to the AI as its own words
    fake2 = StreamingFake({"main": ["Hi."]})
    _use(fake2)
    _events(client.post("/api/chat/stream", headers=auth,
                        json={"message": "hello again", "conversation_id": ev[0]["conversation_id"]}))
    assert all("trouble reaching" not in c["text"] for c in fake2.calls[0]["contents"])


def test_stream_cut_off_keeps_partial_reply(client, auth):
    from app.services.gemini import GeminiError
    fake = StreamingFake({"main": ["Hey, ", "that sounds", GeminiError("upstream_error", "cut")]})
    _use(fake)
    ev = _events(client.post("/api/chat/stream", headers=auth, json={"message": "rough day"}))
    assert ev[-1]["type"] == "done" and ev[-1]["cut_off"] is True
    assert ev[-1]["assistant_message"]["content"].startswith("Hey, that sounds")


def test_crisis_detected_in_telugu_and_hindi():
    from app.services.safety import screen
    assert screen("నాకు చనిపోవాలని ఉంది") == "self_harm"
    assert screen("నాకు బతకాలని లేదు") == "self_harm"
    assert screen("nenu champukuntanu") == "self_harm"
    assert screen("मैं मरना चाहता हूँ") == "self_harm"
    assert screen("ఎలా చనిపోవాలి") == "method_request"
    assert screen("ఈ రోజు బాగుంది") is None and screen("मैं खुश हूँ") is None


def test_companion_replies_in_the_chosen_language(client, auth, gemini_client):
    client.patch("/api/users/me", headers=auth, json={"language": "te"})
    assert client.get("/api/auth/me", headers=auth).json()["language"] == "te"
    gemini_client.responses = ["సరే, నేను ఇక్కడే ఉన్నాను."]
    client.post("/api/chat", headers=auth, json={"message": "hi"})
    assert "Reply in Telugu" in gemini_client.calls[-1]["system"]
    gemini_client.responses = ["ठीक है।"]
    client.post("/api/chat", headers=auth, json={"message": "hi", "language": "hi"})
    assert "Reply in Hindi" in gemini_client.calls[-1]["system"]
