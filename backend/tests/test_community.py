"""Usernames, follows, close connections, privacy, habits, XP rules, streaks, badges, leaderboard."""

import uuid
from datetime import timedelta

import pytest

from app.db import SessionLocal
from app.models import CheckIn, XPEvent, utcnow
from app.services import gamification as game


def user(client, username, name=None):
    r = client.post("/api/auth/register", json={"email": f"{username}-{uuid.uuid4().hex[:5]}@example.com",
                                                "password": "password123", "display_name": name or username.title(),
                                                "username": username})
    assert r.status_code == 201, r.text
    assert r.json()["user"]["username"] == username
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def connect(client, a, b, b_name, close=False, a_name=None):
    """a follows b, b accepts (and optionally marks a as close)."""
    client.post(f"/api/social/follow/{b_name}", headers=a)
    req = client.get("/api/social/requests", headers=b).json()["items"][0]
    assert client.post(f"/api/social/requests/{req['id']}/accept", headers=b).status_code == 200
    if close:  # either side may ask; here the follower asks and the other accepts
        client.post(f"/api/social/close/{b_name}", headers=a)
        assert client.post(f"/api/social/close/{a_name}/accept", headers=b).json()["relationship"]["close"]


def test_usernames_unique_valid_and_searchable(client):
    a = user(client, "shivam")
    r = client.post("/api/auth/register", json={"email": "x@example.com", "password": "password123",
                                                "display_name": "X", "username": "shivam"})
    assert r.status_code == 409
    for bad in ("ab", "has space", "admin", ".dot", "UPPER!"):
        r = client.post("/api/auth/register", json={"email": f"{uuid.uuid4().hex[:6]}@e.com", "password": "password123",
                                                    "display_name": "X", "username": bad})
        assert r.status_code == 422, bad
    user(client, "nayana", "Nayana R")
    found = client.get("/api/social/search?q=nay", headers=a).json()["items"]
    assert [f["username"] for f in found] == ["nayana"] and found[0]["relationship"]["you_follow"] == "none"
    assert client.get("/api/social/search?q=Nayana R", headers=a).json()["items"][0]["username"] == "nayana"
    assert client.get("/api/social/search?q=shivam", headers=a).json()["items"] == []  # yourself is not listed
    r = client.post("/api/auth/register", json={"email": "auto.name@example.com", "password": "password123",
                                                "display_name": "Auto"})
    assert r.json()["user"]["username"] == "autoname"  # generated when not given
    assert client.get("/api/social/username-available?name=nayana", headers=a).json()["available"] is False


def test_follow_request_accept_decline_unfollow(client):
    a, b = user(client, "anu"), user(client, "bala")
    assert client.post("/api/social/follow/anu", headers=a).status_code == 422  # self
    card = client.post("/api/social/follow/bala", headers=a).json()
    assert card["relationship"]["you_follow"] == "pending"
    reqs = client.get("/api/social/requests", headers=b).json()["items"]
    assert len(reqs) == 1 and reqs[0]["username"] == "anu"
    client.post(f"/api/social/requests/{reqs[0]['id']}/decline", headers=b)
    assert client.get("/api/social/users/bala", headers=a).json()["relationship"]["you_follow"] == "none"
    connect(client, a, b, "bala")
    assert client.get("/api/social/users/bala", headers=a).json()["relationship"]["you_follow"] == "accepted"
    assert client.get("/api/social/me", headers=b).json()["counts"]["followers"] == 1
    client.delete("/api/social/follow/bala", headers=a)
    assert client.get("/api/social/me", headers=b).json()["counts"]["followers"] == 0
    # close friends need a connection first
    assert client.post("/api/social/close/anu", headers=b).status_code == 409


def test_privacy_matrix(client):
    owner = user(client, "owner")
    stranger, follower, close = user(client, "stranger"), user(client, "follower"), user(client, "closefriend")
    connect(client, follower, owner, "owner")
    connect(client, close, owner, "owner", close=True, a_name="closefriend")
    client.post("/api/habits", headers=owner, json={"kind": "water", "value": 1500})
    client.post("/api/habits", headers=owner, json={"kind": "sleep", "value": 8})
    client.post("/api/checkins", headers=owner, json={"emotions": ["anxious", "tired"], "intensity": 4,
                                                      "note": "exam stress"})
    client.patch("/api/social/me", headers=owner, json={"habit_audience": {"sleep": "close"}})

    p = client.get("/api/social/users/owner", headers=stranger).json()
    assert p["level"] >= 1 and p["badges"] and p["streak"]["current"] == 1  # public
    assert p["habits"] is None and p["mood"] is None and "habits" in p["hidden"]

    p = client.get("/api/social/users/owner", headers=follower).json()
    assert set(p["habits"]["habits"]) == {"water", "exercise", "caffeine", "steps"}  # sleep is close-only
    assert p["habits"]["habits"]["water"]["points"][-1]["value"] == 1500
    assert p["mood"] is None

    p = client.get("/api/social/users/owner", headers=close).json()
    assert "sleep" in p["habits"]["habits"]
    mood = p["mood"]
    assert mood["days"][-1]["main_feeling"] in ("anxious", "tired") and mood["days"][-1]["tone"] == "mostly difficult"
    flat = str(p)
    assert "exam stress" not in flat and "intensity" not in str(mood) and "@example.com" not in flat

    client.patch("/api/social/me", headers=owner, json={"mood_for_close": False})
    p = client.get("/api/social/users/owner", headers=close).json()
    assert p["mood"] is None and "doesn't share mood" in p["hidden"]["mood"]


def test_habits_goals_and_healthy_xp(client):
    a = user(client, "habitual")
    r = client.post("/api/habits", headers=a, json={"kind": "water", "value": 1000}).json()
    # half the water goal: 5 for logging + 5 (50% of 10)
    assert r["totals"]["water"] == 1000 and not r["met"]["water"] and r["xp_gained"] == 10
    assert r["xp"]["water"]["xp"] == 5 and r["progress"]["xp_today"] == 10
    r = client.post("/api/habits", headers=a, json={"kind": "water", "value": 1000}).json()
    assert r["met"]["water"] and r["xp_gained"] == 5 and r["xp"]["water"]["xp"] == 10
    # sleep: 7-9 h is full marks, a little off is half, under 5 h costs XP
    r = client.post("/api/habits", headers=a, json={"kind": "sleep", "value": 4}).json()
    assert r["xp"]["sleep"]["xp"] == -5 and r["xp_gained"] == -5
    r = client.post("/api/habits", headers=a, json={"kind": "sleep", "value": 3.5}).json()
    assert r["met"]["sleep"] and r["xp"]["sleep"]["xp"] == 10 and r["xp_gained"] == 15
    sid = next(l["id"] for l in r["logs"] if l["kind"] == "sleep" and l["value"] == 3.5)
    r = client.post("/api/habits", headers=a, json={"kind": "sleep", "value": 3}).json()
    assert not r["met"]["sleep"] and r["xp"]["sleep"]["xp"] == 0  # 7.5 + 3 = 10.5 h: too much, no XP
    me = client.get("/api/social/me", headers=a).json()["progress"]
    assert me["xp_today"] == 5 + 10  # log + water
    # caffeine: within 400 mg earns a little, over it takes some away
    r = client.post("/api/habits", headers=a, json={"kind": "caffeine", "value": 95, "label": "coffee"}).json()
    assert r["met"]["caffeine"] and r["xp"]["caffeine"]["xp"] == 5
    r = client.post("/api/habits", headers=a, json={"kind": "caffeine", "value": 400}).json()
    assert not r["met"]["caffeine"] and r["xp"]["caffeine"]["xp"] == -5 and r["xp_gained"] == -10
    assert client.get("/api/social/me", headers=a).json()["progress"]["xp_today"] == 5 + 10 - 5
    # exercise counts up to 120 min; validation
    assert client.post("/api/habits", headers=a, json={"kind": "exercise", "value": 0}).status_code == 422
    assert client.post("/api/habits", headers=a, json={"kind": "water", "value": 5000}).status_code == 422
    assert client.post("/api/habits", headers=a, json={"kind": "steps", "value": 100, "day": "2001-01-01"}).status_code == 422
    assert client.delete(f"/api/habits/{sid}", headers=a).status_code == 200
    t = client.get("/api/habits?days=7", headers=a).json()
    assert t["habits"]["water"]["points"][-1]["met"] and len(t["habits"]["water"]["points"]) == 7
    assert client.put("/api/habits/goals", headers=a, json={"water": 2500}).json()["water"] == 2500
    assert not client.get("/api/habits/today", headers=a).json()["met"]["water"]  # 2000 < new goal 2500


def test_xp_rules_caps_and_no_mood_xp(client):
    a = user(client, "earner")
    x1 = client.post("/api/checkins", headers=a, json={"emotions": ["sad"], "intensity": 5}).json()["xp_gained"]
    x2 = client.post("/api/checkins", headers=a, json={"emotions": ["happy"], "intensity": 5}).json()["xp_gained"]
    assert x1 == 10 + 2 and x2 == 0  # once a day (+ streak bonus), and the feeling itself doesn't matter
    for i in range(4):
        client.post("/api/interventions", headers=a, json={"activity_id": "box_breathing", "action": "completed"})
    prog = client.get("/api/social/me", headers=a).json()["progress"]
    assert prog["xp_today"] == 12 + 30  # wellness capped at 3 a day
    assert game.level_for(0)["level"] == 1 and game.level_for(100)["level"] == 2 and game.level_for(1000)["level"] == 5
    assert game.level_for(150)["progress"] == 0.25


def test_daily_cap(client):
    a = user(client, "grinder")
    client.post("/api/checkins", headers=a, json={"emotions": ["calm"]})
    for _ in range(3):
        client.post("/api/interventions", headers=a, json={"activity_id": "mindful_minute", "action": "completed"})
    for kind, v in (("water", 2000), ("sleep", 8), ("exercise", 45), ("caffeine", 50), ("steps", 9000)):
        client.post("/api/habits", headers=a, json={"kind": kind, "value": v})
    for i in range(2):
        e = client.post("/api/journal", headers=a, json={"title": f"t{i}", "content": "today was fine", "status": "saved"})
        assert e.status_code == 201
    assert client.get("/api/social/me", headers=a).json()["progress"]["xp_today"] == 122
    for _ in range(2):  # +30 would make 152
        sid = client.post("/api/assessments", headers=a).json()["id"]
        client.post(f"/api/assessments/{sid}/complete", headers=a)
    assert client.get("/api/social/me", headers=a).json()["progress"]["xp_today"] == game.DAILY_CAP


def test_single_day_streak_counts_any_healthy_action(client):
    a = user(client, "steady")
    uid = client.get("/api/auth/me", headers=a).json()["id"]
    db = SessionLocal()
    today = utcnow().astimezone(__import__("zoneinfo").ZoneInfo("Asia/Kolkata")).date()
    for d, src in zip(range(1, 7), ["habit_log", "wellness", "journal", "checkin", "session", "habit_goal"]):
        db.add(XPEvent(user_id=uid, key=f"seed:{d}", source=src, amount=5, day=(today - timedelta(days=d)).isoformat()))
    db.add(CheckIn(user_id=uid, emotions=["calm"], created_at=utcnow() - timedelta(days=3)))
    db.commit()
    db.close()
    assert client.get("/api/social/me", headers=a).json()["progress"]["streak"] == {"current": 6, "best": 6,
                                                                                    "done_today": False}
    client.post("/api/habits", headers=a, json={"kind": "water", "value": 250})  # any healthy action today
    prog = client.get("/api/social/me", headers=a).json()["progress"]
    assert prog["streak"] == {"current": 7, "best": 7, "done_today": True}
    assert {"first_checkin", "streak_7"} <= {b["id"] for b in prog["badges"]}
    b = user(client, "pal")
    connect(client, b, a, "steady")
    assert "connector" in {x["id"] for x in client.get("/api/social/me", headers=b).json()["progress"]["badges"]}


def test_leaderboard_scopes_and_opt_out(client):
    a, b, c = user(client, "lead_a"), user(client, "lead_b"), user(client, "lead_c")
    connect(client, a, b, "lead_b")
    client.post("/api/checkins", headers=b, json={"emotions": ["calm"]})
    client.post("/api/habits", headers=c, json={"kind": "water", "value": 2000})
    lb = client.get("/api/social/leaderboard?scope=following", headers=a).json()["items"]
    assert [i["username"] for i in lb] == ["lead_b", "lead_a"] and lb[1]["is_you"]
    everyone = [i["username"] for i in client.get("/api/social/leaderboard?scope=everyone", headers=a).json()["items"]]
    assert {"lead_a", "lead_b", "lead_c"} <= set(everyone) and everyone.index("lead_b") < everyone.index("lead_a")
    client.patch("/api/social/me", headers=c, json={"leaderboard_opt_in": False})
    everyone = [i["username"] for i in client.get("/api/social/leaderboard?scope=everyone", headers=a).json()["items"]]
    assert "lead_c" not in everyone


@pytest.mark.parametrize("path", ["/api/social/users/nobody", "/api/social/follow/nobody"])
def test_unknown_user(client, auth, path):
    method = client.get if "users" in path else client.post
    assert method(path, headers=auth).status_code == 404


def test_account_deletion_removes_social_data(client):
    a, b = user(client, "leaver"), user(client, "stayer")
    connect(client, b, a, "leaver")
    client.post("/api/habits", headers=a, json={"kind": "water", "value": 500})
    assert client.request("DELETE", "/api/users/me", headers=a, json={"password": "password123"}).status_code == 204
    assert client.get("/api/social/me", headers=b).json()["counts"]["following"] == 0
    assert client.get("/api/social/users/leaver", headers=b).status_code == 404


def test_friends_leaderboard_includes_followers(client):
    a, b = user(client, "fr_a"), user(client, "fr_b")
    connect(client, b, a, "fr_a")  # b follows a; a never followed back
    names = [i["username"] for i in client.get("/api/social/leaderboard?scope=following", headers=a).json()["items"]]
    assert set(names) == {"fr_a", "fr_b"}


def test_mutual_close_friends(client):
    a, b, c = user(client, "init_a"), user(client, "recv_b"), user(client, "other_c")
    client.post("/api/checkins", headers=a, json={"emotions": ["happy"]})
    client.post("/api/checkins", headers=b, json={"emotions": ["sad"]})
    assert client.post("/api/social/close/recv_b", headers=a).status_code == 409  # not connected yet
    connect(client, a, b, "recv_b")  # a follows b (a initiated the connection)
    r = client.post("/api/social/close/recv_b", headers=a).json()["relationship"]  # the initiator can ask
    assert r["close_request"] == "sent" and not r["close"]
    assert client.get("/api/social/me", headers=b).json()["counts"]["close_requests"] == 1
    assert client.get("/api/social/close", headers=b).json()["incoming"][0]["username"] == "init_a"
    assert client.get("/api/social/users/recv_b", headers=a).json()["mood"] is None  # not until accepted
    assert client.post("/api/social/close/init_a/accept", headers=b).json()["relationship"]["close"]
    # both directions now: each sees the other's limited mood
    assert client.get("/api/social/users/recv_b", headers=a).json()["mood"]["days"][-1]["main_feeling"] == "sad"
    assert client.get("/api/social/users/init_a", headers=b).json()["mood"]["days"][-1]["main_feeling"] == "happy"
    assert client.get("/api/social/users/init_a", headers=c).json()["mood"] is None
    assert client.get("/api/social/me", headers=a).json()["counts"]["close"] == 1
    # either can end it
    client.delete("/api/social/close/init_a", headers=b)
    assert client.get("/api/social/users/recv_b", headers=a).json()["mood"] is None
    # asking back when the other already asked accepts it
    client.post("/api/social/close/init_a", headers=b)
    assert client.post("/api/social/close/recv_b", headers=a).json()["relationship"]["close"]
    # removing the only connection also ends the close friendship
    client.delete("/api/social/follow/recv_b", headers=a)
    assert client.get("/api/social/users/recv_b", headers=a).json()["relationship"]["close"] is False
    assert client.get("/api/social/close", headers=a).json() == {"friends": [], "incoming": [], "outgoing": []}


def test_habit_xp_differs_with_progress_and_penalties_are_capped(client):
    a, b = user(client, "more_done"), user(client, "less_done")
    client.post("/api/habits", headers=a, json={"kind": "steps", "value": 7000})
    client.post("/api/habits", headers=a, json={"kind": "exercise", "value": 15})
    client.post("/api/habits", headers=b, json={"kind": "steps", "value": 700})
    xa = client.get("/api/social/me", headers=a).json()["progress"]["xp_today"]
    xb = client.get("/api/social/me", headers=b).json()["progress"]["xp_today"]
    assert (xa, xb) == (5 + 10 + 5, 5 + 1)
    c = user(client, "rough_day")
    client.post("/api/habits", headers=c, json={"kind": "sleep", "value": 3})
    r = client.post("/api/habits", headers=c, json={"kind": "caffeine", "value": 600}).json()
    r = client.post("/api/habits", headers=c, json={"kind": "caffeine", "value": 300}).json()
    assert r["xp"]["caffeine"]["xp"] == -10 and r["xp"]["sleep"]["xp"] == -5
    assert r["progress"]["xp_today"] == 5 - 15  # log XP, penalties capped at -15
    assert r["progress"]["level"] == 1  # level never drops below 1
