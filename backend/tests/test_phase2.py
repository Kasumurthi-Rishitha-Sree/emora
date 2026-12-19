from datetime import datetime, timedelta

from app.models import JournalEntry, Meetup, MeetupRsvp, utcnow
from tests.conftest import register
from tests.test_contacts_sos import _add_contact


def _u(client, name):
    h, u = register(client, name=name)
    client.patch("/api/social/me", headers=h, json={"username": f"{name.lower()}_{u['id'][:4]}"})
    return h, client.get("/api/auth/me", headers=h).json()


# ---------------- circles ----------------
def test_circle_aliases_posts_safety_reports_and_moderation(client, auth):
    c = client.post("/api/circles", headers=auth, json={"name": "Exam warriors", "topic": "exam_stress", "language": "te"}).json()
    assert c["role"] == "moderator" and c["alias"] and c["prompt"]
    h2, _ = _u(client, "Ravi")
    h3, _ = _u(client, "Meena")
    assert client.post(f"/api/circles/{c['id']}/posts", headers=h2, json={"body": "hi"}).status_code == 403
    client.post(f"/api/circles/{c['id']}/join", headers=h2)
    client.post(f"/api/circles/{c['id']}/join", headers=h3)
    p = client.post(f"/api/circles/{c['id']}/posts", headers=h2, json={"body": "Maths tomorrow, so nervous"}).json()
    feed = client.get(f"/api/circles/{c['id']}/posts", headers=h3).json()
    assert feed["items"][0]["author"] not in ("Ravi",) and feed["items"][0]["body"].startswith("Maths")
    # method questions are never shown to others
    unsafe = client.post(f"/api/circles/{c['id']}/posts", headers=h2, json={"body": "how many pills would kill me"}).json()
    assert unsafe["status"] == "hidden" and unsafe["safety"]["crisis"] is True
    assert all("pills" not in i["body"] for i in client.get(f"/api/circles/{c['id']}/posts", headers=h3).json()["items"])
    # two reports hide a post
    client.post(f"/api/circles/{c['id']}/posts/{p['id']}/report", headers=h3, json={})
    r = client.post(f"/api/circles/{c['id']}/posts/{p['id']}/report", headers=auth, json={})
    assert r.json()["status"] == "hidden"
    assert client.post(f"/api/circles/{c['id']}/posts/{p['id']}/show", headers=h3).status_code == 403
    assert client.post(f"/api/circles/{c['id']}/posts/{p['id']}/show", headers=auth).json()["status"] == "visible"
    # reveal name
    client.patch(f"/api/circles/{c['id']}/me?show=true", headers=h2)
    names = [i["author"] for i in client.get(f"/api/circles/{c['id']}/posts", headers=h3).json()["items"]]
    assert "Ravi" in names


def test_circle_is_capped_at_eight(client, auth):
    c = client.post("/api/circles", headers=auth, json={"name": "Small group", "topic": "general"}).json()
    for i in range(7):
        h, _ = register(client, name=f"P{i}")
        assert client.post(f"/api/circles/{c['id']}/join", headers=h).status_code == 200
    h, _ = register(client, name="Late")
    assert client.post(f"/api/circles/{c['id']}/join", headers=h).status_code == 409


# ---------------- listeners ----------------
def test_listener_training_chat_rating_levels_and_report(client, auth):
    hl, lu = _u(client, "Listener")
    client.post("/api/listeners/me", headers=hl, json={"languages": ["te", "en"], "bio": "Here to listen"})
    assert client.post("/api/listeners/me/training", headers=hl, json={"answers": [0, 0, 0, 0, 0]}).json()["passed"] is False
    ok = client.post("/api/listeners/me/training", headers=hl, json={"answers": [1, 1, 0, 1, 1]}).json()
    assert ok["passed"] and ok["profile"]["status"] == "active" and ok["profile"]["level"] == "listener"
    found = client.get("/api/listeners?language=te", headers=auth).json()["items"]
    assert found[0]["username"] == lu["username"]
    chat = client.post("/api/listeners/chats", headers=auth, json={"listener": lu["username"]}).json()
    # can't rate before the listener replied
    assert client.post(f"/api/listeners/chats/{chat['id']}/rate", headers=auth, json={"heard": 5, "kind": 5, "again": True}).status_code == 409
    r = client.post(f"/api/listeners/chats/{chat['id']}/messages", headers=auth, json={"body": "nenu champukuntanu"}).json()
    assert r["safety"]["crisis"] is True
    assert client.get(f"/api/listeners/chats/{chat['id']}", headers=hl).json()["handover"]
    client.post(f"/api/listeners/chats/{chat['id']}/messages", headers=hl, json={"body": "I'm here with you."})
    assert client.post(f"/api/listeners/chats/{chat['id']}/rate", headers=hl, json={"heard": 5, "kind": 5, "again": True}).status_code == 403
    assert client.post(f"/api/listeners/chats/{chat['id']}/rate", headers=auth, json={"heard": 5, "kind": 4, "again": True}).json()["ok"]
    assert client.post(f"/api/listeners/chats/{chat['id']}/rate", headers=auth, json={"heard": 5, "kind": 4, "again": True}).status_code == 409
    me = client.get("/api/listeners/me", headers=hl).json()["profile"]
    assert me["ratings"] == 1 and me["score"] == 4.5 and me["level"] == "listener"
    # a report pauses the listener
    client.post(f"/api/listeners/chats/{chat['id']}/report", headers=auth, json={"reason": "rude"})
    me = client.get("/api/listeners/me", headers=hl).json()["profile"]
    assert me["status"] == "paused" and me["paused_reason"]
    assert client.post("/api/listeners/me/pause?paused=false", headers=hl).status_code == 409


def test_listener_levels_from_weighted_ratings(client):
    hl, lu = _u(client, "Mentor")
    client.post("/api/listeners/me", headers=hl, json={"languages": ["en"]})
    client.post("/api/listeners/me/training", headers=hl, json={"answers": [1, 1, 0, 1, 1]})
    for i in range(5):
        h, _ = register(client, name=f"S{i}")
        chat = client.post("/api/listeners/chats", headers=h, json={"listener": lu["username"]}).json()
        client.post(f"/api/listeners/chats/{chat['id']}/messages", headers=hl, json={"body": "Hi, I'm listening."})
        client.post(f"/api/listeners/chats/{chat['id']}/rate", headers=h, json={"heard": 5, "kind": 4, "again": True})
    p = client.get("/api/listeners/me", headers=hl).json()["profile"]
    assert p["ratings"] == 5 and p["level"] == "trusted" and p["would_talk_again_pct"] == 100


# ---------------- meetups ----------------
def _future(hours_from_now_day: int = 1, hour: int = 10, length: int = 2):
    from zoneinfo import ZoneInfo
    d = (datetime.now(ZoneInfo("Asia/Kolkata")) + timedelta(days=hours_from_now_day)).replace(hour=hour, minute=0, second=0, microsecond=0)
    return d.isoformat(), (d + timedelta(hours=length)).isoformat()


def test_meetup_rules_privacy_group_size_and_home_safe(client, auth, fake_email):
    s, e = _future()
    body = {"title": "Sunday walk", "category": "walk", "area": "Benz Circle, Vijayawada", "venue": "Gate 2, Raghavaiah Park",
            "starts_at": s, "ends_at": e, "public_place": True, "adult": True}
    assert client.post("/api/meetups", headers=auth, json=body).status_code == 409  # needs a confirmed trusted contact
    _add_contact(client, auth, fake_email)
    late_s, late_e = _future(hour=21)
    assert client.post("/api/meetups", headers=auth, json={**body, "starts_at": late_s, "ends_at": late_e}).status_code == 422
    assert client.post("/api/meetups", headers=auth, json={**body, "public_place": False}).status_code == 422
    m = client.post("/api/meetups", headers=auth, json=body).json()
    assert m["venue"] and m["people"] == 1 and m["confirmed"] is False
    guests = []
    for i in range(3):
        h, _ = register(client, name=f"G{i}")
        _add_contact(client, h, fake_email, email=f"g{i}@example.com")
        g = client.post(f"/api/meetups/{m['id']}/rsvp", headers=h, json={"adult": True}).json()
        assert g["venue"] is None  # exact place hidden until accepted
        guests.append(h)
    host_view = client.get("/api/meetups", headers=auth).json()["items"][0]
    for r in host_view["requests"]:
        if r["status"] == "requested":
            client.post(f"/api/meetups/{m['id']}/requests/{r['id']}/accept", headers=auth)
    g0 = client.get("/api/meetups", headers=guests[0]).json()["items"][0]
    assert g0["venue"] == "Gate 2, Raghavaiah Park" and g0["confirmed"] is True and g0["people"] == 4
    # women-only needs self-declaration
    ws, we = _future(hour=11)
    wm = client.post("/api/meetups", headers=auth, json={**body, "starts_at": ws, "ends_at": we, "women_only": True}).json()
    assert client.post(f"/api/meetups/{wm['id']}/rsvp", headers=guests[1], json={"adult": True}).status_code == 422


def test_overdue_home_safe_emails_trusted_contacts(client, auth, fake_email):
    from app.db import SessionLocal
    from app.routers.meetups import check_overdue

    _add_contact(client, auth, fake_email)
    me = client.get("/api/auth/me", headers=auth).json()
    db = SessionLocal()
    try:
        m = Meetup(host_id=me["id"], title="Study group", category="study", area="Library road", venue="City library",
                   starts_at=utcnow() - timedelta(hours=5), ends_at=utcnow() - timedelta(hours=3))
        db.add(m)
        db.flush()
        db.add(MeetupRsvp(meetup_id=m.id, user_id=me["id"], status="host", checked_in_at=utcnow() - timedelta(hours=4)))
        db.commit()
        before = len(fake_email.sent)
        assert check_overdue(db) == 1
        assert check_overdue(db) == 0  # only once
        mail = fake_email.sent[before:][-1]
        assert "home safe" in mail["text"] and "Library road" in mail["text"]
    finally:
        db.close()


# ---------------- screening ----------------
def test_phq9_and_gad7_scoring_and_urgent_item(client, auth):
    q = client.get("/api/screening/phq9", headers=auth).json()
    assert len(q["questions"]) == 9 and "not a diagnosis" in q["disclaimer"]
    r = client.post("/api/screening/phq9", headers=auth, json={"answers": [1, 1, 1, 1, 1, 1, 1, 0, 0]}).json()
    assert r["score"] == 7 and r["severity"] == "mild" and r["urgent"] is False
    r = client.post("/api/screening/phq9", headers=auth, json={"answers": [0, 0, 0, 0, 0, 0, 0, 0, 1]}).json()
    assert r["urgent"] is True and r["resources"]
    g = client.post("/api/screening/gad7", headers=auth, json={"answers": [3, 3, 3, 2, 2, 2, 2]}).json()
    assert g["score"] == 17 and g["severity"] == "severe"
    assert client.post("/api/screening/gad7", headers=auth, json={"answers": [1] * 9}).status_code == 422
    assert len(client.get("/api/screening", headers=auth).json()["items"]) == 3


# ---------------- signals ----------------
def test_signals_compare_with_own_past(client, auth):
    from app.db import SessionLocal
    from app.services.signals import compute
    from app.models import User

    me = client.get("/api/auth/me", headers=auth).json()
    db = SessionLocal()
    try:
        calm = "Today we went to college and had lunch with friends and then studied for a while at the library. " * 6
        heavy = "I always fail and nothing ever works, I never get anything right, I am completely alone, everyone leaves me. " * 10
        for d in (10, 14, 18):
            db.add(JournalEntry(user_id=me["id"], title="t", content=calm, status="saved",
                                created_at=utcnow() - timedelta(days=d)))
        db.add(JournalEntry(user_id=me["id"], title="t", content=heavy, status="saved", created_at=utcnow() - timedelta(days=1)))
        db.commit()
        keys = {s["key"] for s in compute(db, db.get(User, me["id"]))["items"]}
        assert {"absolutist", "first_person"} <= keys
    finally:
        db.close()
    assert "signals" in client.get("/api/insights?days=30", headers=auth).json()


