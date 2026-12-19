import json
import os
import tempfile
import uuid

_DB_DIR = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_DB_DIR}/test.db"
os.environ["JWT_SECRET"] = "test-secret-test-secret-test-secret-123"
os.environ["EMAIL_PROVIDER"] = "none"
os.environ.pop("GEMINI_API_KEY", None)
os.environ["FACE_MODEL_ENABLED"] = "false"
os.environ["BACKGROUND_WATCHERS"] = "false"
os.environ["TRANSCRIPTION_ENABLED"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.ratelimit import limiter  # noqa: E402
from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services import email as email_mod  # noqa: E402
from app.services import sos as sos_mod  # noqa: E402
from app.services.email import SendResult  # noqa: E402
from app.services.gemini import GeminiError, GeminiService, get_chat_gemini_service, get_gemini_service  # noqa: E402


class FakeGeminiClient:
    """Stands in for the real Gemini API. `responses` items: str (returned), Exception (raised)."""

    def __init__(self):
        self.responses: list = []
        self.calls: list[dict] = []
        self.default: str | None = "That sounds like a lot to carry today."

    def generate(self, *, system, contents, json_schema, temperature, model=None, thinking=None):
        self.calls.append({"system": system, "contents": contents, "json_schema": json_schema, "model": model})
        if self.responses:
            r = self.responses.pop(0)
        else:
            r = self.default
        if isinstance(r, Exception):
            raise r
        if r is None:
            raise GeminiError("upstream_error", "no fake response")
        return r


class FakeEmail(email_mod.EmailProvider):
    name = "fake"

    def __init__(self):
        self.sent: list[dict] = []
        self.plan: list[SendResult] = []  # results to return in order; default accepted

    @property
    def configured(self):
        return True

    def send(self, to, subject, text, reply_to=None):
        self.sent.append({"to": to, "subject": subject, "text": text, "reply_to": reply_to})
        if self.plan:
            return self.plan.pop(0)
        return SendResult("provider_accepted", self.name, message_id=f"msg-{len(self.sent)}")


@pytest.fixture(autouse=True)
def _fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    limiter.reset()
    yield


@pytest.fixture
def gemini_client():
    return FakeGeminiClient()


@pytest.fixture
def fake_email(monkeypatch):
    fe = FakeEmail()
    email_mod.set_email_provider(fe)
    monkeypatch.setattr(sos_mod.time, "sleep", lambda s: None)
    yield fe
    email_mod.set_email_provider(None)


@pytest.fixture
def client(gemini_client, fake_email):
    app.dependency_overrides[get_gemini_service] = lambda: GeminiService(gemini_client, "fake-gemini")
    app.dependency_overrides[get_chat_gemini_service] = lambda: GeminiService(gemini_client, "fake-gemini")
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def register(client, email=None, password="password123", name="Asha"):
    email = email or f"user-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/api/auth/register", json={"email": email, "password": password, "display_name": name})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}, r.json()["user"]


@pytest.fixture
def auth(client):
    headers, _ = register(client)
    return headers


def journal_json(**over) -> str:
    base = {
        "primary_emotion": "overwhelmed", "secondary_emotions": ["anxious", "relief"],
        "expressed_emotions": ["tired"], "inferred_emotions": ["anxious"],
        "intensity": 0.7, "confidence": 0.8,
        "evidence": ["I cannot manage everything", "this quote is invented"],
        "possible_concerns": ["possibly workload"], "interpretation": "It sounds like a heavy week.",
        "reflection_question": "What feels most difficult right now?",
        "response": "That is a lot to hold at once.", "is_ambiguous": False, "uncertainty": None,
    }
    base.update(over)
    return json.dumps(base)
