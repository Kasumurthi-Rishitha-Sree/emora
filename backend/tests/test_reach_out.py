import json

from app.services.gemini import GeminiError


def test_drafts_come_from_ai_and_are_never_sent(client, auth, gemini_client):
    gemini_client.responses = [json.dumps({"drafts": ["Hey Priya, miss you. Tea this week?", "Hi Priya!", "Priya, call?"]})]
    r = client.post("/api/reach-out/draft", headers=auth,
                    json={"person": "Priya", "relationship": "friend", "tone": "light", "language": "Telugu"})
    body = r.json()
    assert r.status_code == 200 and body["source"] == "ai_generated" and len(body["drafts"]) == 3
    prompt = gemini_client.calls[-1]["contents"][0]["text"]
    assert "Priya" in prompt and "Telugu" in prompt


def test_drafts_fall_back_to_labelled_templates(client, auth, gemini_client):
    gemini_client.responses = [GeminiError("rate_limited", "x")] * 6
    r = client.post("/api/reach-out/draft", headers=auth, json={"person": "Arjun", "situation": "exams are crushing me"})
    body = r.json()
    assert body["source"] == "template" and "Arjun" in body["drafts"][0]


def test_crisis_words_in_a_draft_bring_safety_resources(client, auth, gemini_client):
    gemini_client.responses = [json.dumps({"drafts": ["Can you come over?"]})]
    r = client.post("/api/reach-out/draft", headers=auth, json={"situation": "I want to kill myself"})
    assert r.json()["safety"]["crisis"] is True


def test_ladder_steps_weekly_count_and_nudges(client, auth):
    client.post("/api/contacts", headers=auth, json={"name": "Amma", "email": "amma@example.com", "relationship": "mother"})
    s = client.get("/api/reach-out", headers=auth).json()
    assert s["week"]["count"] == 0 and s["next_step"] == 1 and s["nudges"][0]["name"] == "Amma"
    r = client.post("/api/reach-out/actions", headers=auth, json={"kind": "ladder", "step": 1})
    assert r.status_code == 201 and r.json()["xp"] > 0
    r = client.post("/api/reach-out/actions", headers=auth, json={"kind": "message", "person": "Amma"})
    s = r.json()["summary"]
    assert s["week"]["count"] == 2 and s["next_step"] == 2 and s["nudges"] == [] and s["week"]["people"] == ["Amma"]


def test_reach_out_needs_login(client):
    assert client.get("/api/reach-out").status_code == 401
