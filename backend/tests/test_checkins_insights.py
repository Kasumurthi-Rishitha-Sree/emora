from datetime import timedelta

from app.db import SessionLocal
from app.models import CheckIn, InterventionInteraction, utcnow
from tests.conftest import journal_json, register


def test_checkin_crud_and_validation(client, auth):
    r = client.post("/api/checkins", headers=auth, json={"emotions": ["Anxiety", "tired"], "intensity": 4,
                                                         "note": "long day"})
    assert r.status_code == 201 and r.json()["emotions"] == ["anxious", "tired"]
    assert client.post("/api/checkins", headers=auth, json={"emotions": []}).status_code == 422
    assert client.post("/api/checkins", headers=auth, json={"emotions": ["blorp"]}).status_code == 422
    assert client.post("/api/checkins", headers=auth, json={"emotions": ["sad"], "intensity": 9}).status_code == 422
    items = client.get("/api/checkins", headers=auth).json()["items"]
    assert len(items) == 1
    assert client.delete(f"/api/checkins/{items[0]['id']}", headers=auth).status_code == 204


def test_insights_empty_is_not_zero(client, auth):
    d = client.get("/api/insights?days=30", headers=auth).json()
    assert d["sufficiency"]["days_with_data"] == 0 and d["sufficiency"]["enough_for_trends"] is False
    assert d["checkins"]["avg_intensity"] is None  # missing, not 0
    assert d["stress"]["available"] is False and d["stress"]["message"] == "Stress evaluation not available"
    assert d["timeline"] == []


def test_insights_mixed_records_and_corrections(client, auth, gemini_client):
    _, user = None, None
    client.post("/api/checkins", headers=auth, json={"emotions": ["anxious"], "intensity": 4})
    client.post("/api/checkins", headers=auth, json={"emotions": ["calm"], "intensity": 2})
    e = client.post("/api/journal", headers=auth, json={"title": "a", "content": "I cannot manage everything",
                                                         "status": "saved"}).json()
    gemini_client.responses = [journal_json()]
    a = client.post(f"/api/journal/{e['id']}/analyze", headers=auth).json()["analysis"]
    client.post(f"/api/journal/{e['id']}/analyses/{a['id']}/feedback", headers=auth,
                json={"verdict": "corrected", "primary_emotion": "tired", "secondary_emotions": []})
    d = client.get("/api/insights?days=7", headers=auth).json()
    assert {x["emotion"] for x in d["checkins"]["emotion_frequency"]} == {"anxious", "calm"}
    assert d["checkins"]["avg_intensity"] == 3.0
    assert [x["emotion"] for x in d["journal"]["emotion_frequency"]] == ["tired"]  # correction wins
    assert d["journal"]["corrected"] == 1
    assert d["timeline"][0]["pleasant"] == 1 and d["timeline"][0]["unpleasant"] == 1


def test_date_filter(client, auth):
    h2, user2 = register(client)
    db = SessionLocal()
    db.add(CheckIn(user_id=user2["id"], emotions=["sad"], intensity=3, created_at=utcnow() - timedelta(days=40)))
    db.add(CheckIn(user_id=user2["id"], emotions=["happy"], intensity=3, created_at=utcnow() - timedelta(days=2)))
    db.commit()
    db.close()
    d = client.get("/api/insights?days=30", headers=h2).json()
    assert [x["emotion"] for x in d["checkins"]["emotion_frequency"]] == ["happy"]
    assert client.get("/api/insights?days=60", headers=h2).json()["checkins"]["count"] == 2
    # other users' data never leaks
    assert client.get("/api/insights?days=60", headers=auth).json()["checkins"]["count"] == 0


def test_association_only_with_enough_days(client):
    h, user = register(client)
    db = SessionLocal()
    for i in range(8):
        when = utcnow() - timedelta(days=i)
        db.add(CheckIn(user_id=user["id"], emotions=["stressed"], intensity=2 if i % 2 else 4, created_at=when))
        if i % 2:
            db.add(InterventionInteraction(user_id=user["id"], activity_id="box_breathing", source="wellness",
                                           action="completed", created_at=when))
    db.commit()
    db.close()
    d = client.get("/api/insights?days=30", headers=h).json()
    assert d["association"] and "not proof" in d["association"]["caveat"]


def test_ai_summary_gets_aggregates_only(client, auth, gemini_client):
    assert client.post("/api/insights/summary", headers=auth).status_code == 422  # no data
    e = client.post("/api/journal", headers=auth, json={"title": "a", "content": "VERY PRIVATE WORDS",
                                                         "status": "saved"}).json()
    gemini_client.responses = [journal_json(evidence=[])]
    client.post(f"/api/journal/{e['id']}/analyze", headers=auth)
    gemini_client.responses = ["You wrote once this week."]
    r = client.post("/api/insights/summary", headers=auth)
    assert r.status_code == 200 and r.json()["source"] == "ai_generated"
    sent = gemini_client.calls[-1]["contents"][0]["text"]
    assert "VERY PRIVATE WORDS" not in sent and '"journal"' in sent


def test_dashboard(client, auth):
    client.post("/api/checkins", headers=auth, json={"emotions": ["calm"]})
    d = client.get("/api/dashboard", headers=auth).json()
    assert d["checkin"]["today"] is True and d["checkin"]["streak_days"] == 1
    assert d["stress"]["available"] is False
    assert d["last_assessment"] is None and d["safety_net"] == {"contacts_total": 0, "contacts_ready": 0}
