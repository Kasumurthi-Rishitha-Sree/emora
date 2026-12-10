from app.services.gemini import GeminiError
from tests.conftest import journal_json, register

ENTRY = "This week was hard. I cannot manage everything and I feel exhausted, but the exam is finally over."


def _create(client, h, content=ENTRY, status="saved"):
    r = client.post("/api/journal", headers=h, json={"title": "Week", "content": content, "status": status})
    assert r.status_code == 201, r.text
    return r.json()


def test_create_edit_autosave_history_delete(client, auth):
    draft = _create(client, auth, content="first thoughts", status="draft")
    assert draft["status"] == "draft" and draft["version"] == 1 and draft["analysis_status"] == "not_analyzed"
    # autosave = PUT with base_version
    r = client.put(f"/api/journal/{draft['id']}", headers=auth,
                   json={"title": "Week", "content": "first thoughts, more", "status": "draft", "base_version": 1})
    assert r.status_code == 200 and r.json()["version"] == 2
    # stale autosave from another tab is rejected, not silently overwritten
    r = client.put(f"/api/journal/{draft['id']}", headers=auth,
                   json={"title": "Week", "content": "old tab", "status": "draft", "base_version": 1})
    assert r.status_code == 409 and r.json()["error"]["details"]["current_version"] == 2
    # explicit save
    r = client.put(f"/api/journal/{draft['id']}", headers=auth,
                   json={"title": "Week", "content": "first thoughts, more", "status": "saved", "base_version": 2})
    assert r.json()["status"] == "saved"
    lst = client.get("/api/journal", headers=auth).json()
    assert lst["total"] == 1 and lst["items"][0]["preview"].startswith("first")
    assert client.delete(f"/api/journal/{draft['id']}", headers=auth).status_code == 204
    assert client.get(f"/api/journal/{draft['id']}", headers=auth).status_code == 404


def test_cannot_save_empty(client, auth):
    r = client.post("/api/journal", headers=auth, json={"title": "", "content": "   ", "status": "saved"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "empty_entry"


def test_analyze_parses_and_validates(client, auth, gemini_client):
    e = _create(client, auth)
    gemini_client.responses = [journal_json()]
    r = client.post(f"/api/journal/{e['id']}/analyze", headers=auth)
    assert r.status_code == 200, r.text
    res = r.json()["analysis"]["result"]
    assert res["primary_emotion"] == "overwhelmed"
    assert res["secondary_emotions"] == ["anxious", "relieved"]  # synonym normalised
    assert res["evidence"] == ["I cannot manage everything"]  # invented quote removed
    assert "removed" in res["uncertainty"]
    assert r.json()["analysis"]["source"] == "ai_interpretation"
    # the private text reached Gemini only inside the analysis prompt
    assert ENTRY in gemini_client.calls[0]["contents"][0]["text"]
    # same content again: cached, no second paid call
    r2 = client.post(f"/api/journal/{e['id']}/analyze", headers=auth)
    assert r2.json()["cached"] is True and len(gemini_client.calls) == 1
    assert client.get(f"/api/journal/{e['id']}", headers=auth).json()["analysis_status"] == "analyzed"


def test_invalid_gemini_output_is_not_saved_as_analysis(client, auth, gemini_client):
    e = _create(client, auth)
    gemini_client.responses = ["not json at all", journal_json(primary_emotion="hungry-ish")]
    r = client.post(f"/api/journal/{e['id']}/analyze", headers=auth)
    assert r.status_code == 502 and r.json()["error"]["code"] == "ai_invalid_output"
    detail = client.get(f"/api/journal/{e['id']}", headers=auth).json()
    assert detail["analysis_status"] == "failed" and detail["emotions"] is None
    assert detail["analyses"][0]["result"] is None


def test_gemini_timeout_and_unavailable_keep_journal_working(client, auth, gemini_client):
    e = _create(client, auth)
    gemini_client.responses = [GeminiError("timeout", "t"), GeminiError("timeout", "t")]
    r = client.post(f"/api/journal/{e['id']}/analyze", headers=auth)
    assert r.status_code == 504 and r.json()["error"]["code"] == "ai_timeout"
    gemini_client.default = None
    gemini_client.responses = [GeminiError("not_configured", "x")]
    r = client.post(f"/api/journal/{e['id']}/analyze", headers=auth)
    assert r.status_code == 503
    # journal still saves and reads while AI is down
    e2 = _create(client, auth, content="AI is down but I can still write.")
    assert client.get(f"/api/journal/{e2['id']}", headers=auth).json()["content"].startswith("AI is down")


def test_empty_entry_not_sent_to_ai(client, auth, gemini_client):
    e = _create(client, auth, content="  ", status="draft")
    r = client.post(f"/api/journal/{e['id']}/analyze", headers=auth)
    assert r.status_code == 422 and not gemini_client.calls


def test_feedback_stored_separately(client, auth, gemini_client):
    e = _create(client, auth)
    gemini_client.responses = [journal_json()]
    a = client.post(f"/api/journal/{e['id']}/analyze", headers=auth).json()["analysis"]
    url = f"/api/journal/{e['id']}/analyses/{a['id']}/feedback"
    r = client.post(url, headers=auth, json={"verdict": "corrected", "primary_emotion": "relieved",
                                             "secondary_emotions": ["tired", "relieved"]})
    assert r.status_code == 201
    assert r.json()["emotions"] == {"primary": "relieved", "secondary": ["tired"], "source": "user_corrected"}
    assert r.json()["analysis"]["result"]["primary_emotion"] == "overwhelmed"  # AI prediction untouched
    assert client.post(url, headers=auth, json={"verdict": "corrected", "primary_emotion": "zzz"}).status_code == 422
    r = client.post(url, headers=auth, json={"verdict": "inaccurate"})
    assert r.json()["emotions"] is None
    assert len(r.json()["analysis"]["corrections"]) == 2


def test_cross_user_isolation(client, gemini_client):
    h1, _ = register(client)
    h2, _ = register(client)
    e = _create(client, h1)
    for method, path, body in [
        ("GET", f"/api/journal/{e['id']}", None),
        ("PUT", f"/api/journal/{e['id']}", {"title": "x", "content": "x", "status": "draft", "base_version": 1}),
        ("DELETE", f"/api/journal/{e['id']}", None),
        ("POST", f"/api/journal/{e['id']}/analyze", None),
    ]:
        r = client.request(method, path, headers=h2, json=body)
        assert r.status_code == 404, (method, path)
    assert client.get("/api/journal", headers=h2).json()["total"] == 0
    assert not gemini_client.calls


def test_crisis_language_surfaces_resources(client, auth, gemini_client):
    e = _create(client, auth, content="Some days I want to die and I don't know who to tell.")
    gemini_client.responses = [journal_json(primary_emotion="sad", evidence=[])]
    r = client.post(f"/api/journal/{e['id']}/analyze", headers=auth)
    s = r.json()["safety"]
    assert s["flag"] == "self_harm" and any(x["phone"] == "14416" for x in s["resources"])


def test_overloaded_model_falls_back(client, auth, gemini_client):
    from app.main import app
    from app.services.gemini import GeminiService, get_gemini_service

    app.dependency_overrides[get_gemini_service] = lambda: GeminiService(gemini_client, "main-model", ["backup-model"])
    e = _create(client, auth)
    busy = GeminiError("upstream_error", "Gemini is busy or temporarily unavailable.")
    gemini_client.responses = [busy, busy, journal_json()]
    r = client.post(f"/api/journal/{e['id']}/analyze", headers=auth)
    assert r.status_code == 200, r.text
    assert r.json()["analysis"]["model"] == "backup-model"
    assert [c["model"] for c in gemini_client.calls] == ["main-model", "main-model", "backup-model"]


def test_bad_key_does_not_fall_back(client, auth, gemini_client):
    from app.main import app
    from app.services.gemini import GeminiService, get_gemini_service

    app.dependency_overrides[get_gemini_service] = lambda: GeminiService(gemini_client, "main-model", ["backup-model"])
    e = _create(client, auth)
    gemini_client.responses = [GeminiError("auth_error", "bad key")]
    r = client.post(f"/api/journal/{e['id']}/analyze", headers=auth)
    assert r.status_code == 503 and len(gemini_client.calls) == 1
