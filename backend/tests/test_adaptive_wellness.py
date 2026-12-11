"""Adaptive suggestions, feedback learning, evidence notes; insights trends; period PDF reports."""

from datetime import timedelta

from app.db import SessionLocal
from app.models import AssessmentSession, CheckIn, utcnow
from app.services.wellness_catalog import ACTIVITIES


def _uid(client, auth):
    return client.get("/api/auth/me", headers=auth).json()["id"]


def test_every_activity_explains_why_with_references():
    for aid, a in ACTIVITIES.items():
        assert a.get("why") and len(a["why"]) > 60, aid
        assert a.get("references"), aid
        for r in a["references"]:
            assert r["type"] in ("paper", "book", "report") and r["citation"]
            if r["type"] == "paper":
                assert r["url"].startswith("https://doi.org/10."), (aid, r)


def test_suggestions_follow_recent_feelings_with_reason_why_and_references(client, auth):
    client.post("/api/checkins", headers=auth, json={"emotions": ["ashamed"], "intensity": 4})
    r = client.get("/api/recommendations", headers=auth).json()
    top = r["items"][0]
    assert top["basis"] == "personal" and "ashamed" in top["reason"]
    assert top["activity_id"] in {"self_compassion_break", "journaling_prompt", "positive_reflection"}
    assert top["why"] and top["references"]


def test_feedback_changes_ranking(client, auth):
    client.post("/api/checkins", headers=auth, json={"emotions": ["anxious"], "intensity": 4})
    first = [i["activity_id"] for i in client.get("/api/recommendations", headers=auth).json()["items"]]
    assert first, "anxiety should produce suggestions"
    target = "progressive_muscle_relaxation"
    for _ in range(3):
        assert client.post("/api/interventions", headers=auth,
                           json={"activity_id": target, "action": "helped"}).status_code == 201
    items = client.get("/api/recommendations", headers=auth).json()["items"]
    assert items[0]["activity_id"] == target
    assert "helped you 3 times" in items[0]["personal_note"]
    # "not really" pushes the first choice down
    loser = items[1]["activity_id"]
    for _ in range(3):
        client.post("/api/interventions", headers=auth, json={"activity_id": loser, "action": "not_helpful"})
    after = [i["activity_id"] for i in client.get("/api/recommendations", headers=auth).json()["items"]]
    assert loser not in after[:2]


def test_old_feelings_fade_and_live_session_strain_counts(client, auth):
    uid = _uid(client, auth)
    db = SessionLocal()
    db.add(CheckIn(user_id=uid, emotions=["lonely"], intensity=5, created_at=utcnow() - timedelta(days=6)))
    db.add(AssessmentSession(user_id=uid, assessment_version="assessment-v1", status="completed",
                             started_at=utcnow() - timedelta(hours=1), completed_at=utcnow(),
                             consolidated={"strain": {"score": 82}, "fusion": {"status": "insufficient_data"}}))
    db.commit()
    db.close()
    top = client.get("/api/recommendations", headers=auth).json()["items"][0]
    assert "strain estimate was high (82)" in top["reason"]  # recent strain outweighs a 6-day-old check-in


def test_no_signal_prefers_what_helped_before(client, auth):
    client.post("/api/interventions", headers=auth, json={"activity_id": "brisk_walk", "action": "helped"})
    items = client.get("/api/recommendations", headers=auth).json()["items"]
    assert items[0]["activity_id"] == "brisk_walk" and items[0]["basis"] == "general"
    assert all(i["basis"] == "general" for i in items)


def test_insights_emotion_lines_and_timestamped_events(client, auth):
    client.patch("/api/users/me", headers=auth, json={"timezone": "Asia/Kolkata"})
    client.post("/api/checkins", headers=auth, json={"emotions": ["anxious", "tired"], "intensity": 3})
    client.post("/api/checkins", headers=auth, json={"emotions": ["anxious"], "intensity": 4})
    d = client.get("/api/insights?days=7", headers=auth).json()
    assert d["emotion_lines"]["keys"][0] == "anxious"
    assert d["emotion_lines"]["days"][-1]["anxious"] == 2 and d["emotion_lines"]["days"][-1]["tired"] == 1
    ev = d["events"]
    assert len(ev) == 2 and ev[0]["source"] == "check-in" and ev[0]["emotions"] == ["anxious"]
    assert ("AM" in ev[0]["local_time"] or "PM" in ev[0]["local_time"]) and ev[0]["detail"] == "intensity 4/5"


def test_period_pdf_reports(client, auth):
    client.post("/api/checkins", headers=auth, json={"emotions": ["calm"], "intensity": 2})
    for period in ("all", "day", "week", "month", "year"):
        r = client.get(f"/api/reports/pdf?period={period}", headers=auth)
        assert r.status_code == 200 and r.content[:4] == b"%PDF", period
        assert f"emora-report-{period}-" in r.headers["content-disposition"]
    assert client.get("/api/reports/pdf?days=30", headers=auth).content[:4] == b"%PDF"  # older report still works
    assert client.get("/api/reports/pdf?period=decade", headers=auth).status_code == 422


def test_period_pdf_empty_account(client, auth):
    r = client.get("/api/reports/pdf?period=all", headers=auth)
    assert r.status_code == 200 and r.content[:4] == b"%PDF"
