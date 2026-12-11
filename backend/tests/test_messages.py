"""Close-friend messaging and the follow-back flow."""

from tests.test_community import connect, user


def make_close(client, a, a_name, b, b_name):
    connect(client, a, b, b_name)
    client.post(f"/api/social/close/{b_name}", headers=a)
    assert client.post(f"/api/social/close/{a_name}/accept", headers=b).json()["relationship"]["close"]


def test_follow_back_after_accepting(client):
    rishi, lisa = user(client, "rishi"), user(client, "lisa")
    client.post("/api/social/follow/lisa", headers=rishi)
    req = client.get("/api/social/requests", headers=lisa).json()["items"][0]
    rel = client.post(f"/api/social/requests/{req['id']}/accept", headers=lisa).json()["relationship"]
    assert rel["follows_you"] is True and rel["you_follow"] == "none"  # -> UI shows "Follow back"
    assert client.post("/api/social/follow/rishi", headers=lisa).json()["relationship"]["you_follow"] == "accepted"  # instant, no second request


def test_only_close_friends_can_message(client):
    a, b, c = user(client, "dm_a"), user(client, "dm_b"), user(client, "dm_c")
    connect(client, c, a, "dm_a")  # connected but not close
    assert client.post("/api/messages/dm_a", headers=c, json={"body": "hi"}).status_code == 403
    make_close(client, a, "dm_a", b, "dm_b")
    r = client.post("/api/messages/dm_b", headers=a, json={"body": "hey, how was the exam?"})
    assert r.status_code == 201 and r.json()["message"]["mine"] and r.json()["safety"] is None
    assert client.get("/api/social/me", headers=b).json()["counts"]["unread_messages"] == 1
    conv = client.get("/api/messages", headers=b).json()
    assert conv["unread_total"] == 1 and conv["items"][0]["username"] == "dm_a" and conv["items"][0]["can_message"]
    t = client.get("/api/messages/dm_a", headers=b).json()
    assert [m["body"] for m in t["items"]] == ["hey, how was the exam?"] and not t["items"][0]["mine"]
    assert client.get("/api/messages/unread", headers=b).json()["unread"] == 0  # read now
    client.post("/api/messages/dm_a", headers=b, json={"body": "went ok!"})
    assert [m["mine"] for m in client.get("/api/messages/dm_b", headers=a).json()["items"]] == [True, False]
    assert client.post("/api/messages/dm_b", headers=a, json={"body": "   "}).status_code == 422
    # ending the close friendship stops sending but keeps the history
    client.delete("/api/social/close/dm_b", headers=a)
    assert client.post("/api/messages/dm_b", headers=a, json={"body": "still there?"}).status_code == 403
    t = client.get("/api/messages/dm_b", headers=a).json()
    assert len(t["items"]) == 2 and t["can_message"] is False


def test_crisis_language_in_messages(client):
    a, b = user(client, "cm_a"), user(client, "cm_b")
    make_close(client, a, "cm_a", b, "cm_b")
    r = client.post("/api/messages/cm_b", headers=a, json={"body": "honestly I want to die"}).json()
    assert r["safety"]["flag"] == "self_harm"  # sender sees helplines
    t = client.get("/api/messages/cm_a", headers=b).json()
    assert t["items"][0]["concern"] is True and "14416" in str(t["support"])  # friend gets a gentle note


def test_deleting_account_removes_messages(client):
    a, b = user(client, "del_a"), user(client, "del_b")
    make_close(client, a, "del_a", b, "del_b")
    client.post("/api/messages/del_b", headers=a, json={"body": "bye"})
    client.request("DELETE", "/api/users/me", headers=a, json={"password": "password123"})
    assert client.get("/api/messages", headers=b).json()["items"] == []


def test_follow_back_is_instant_and_heart_is_available(client):
    from tests.test_community import user
    lisa = user(client, "lisa_k")
    rishi = user(client, "rishi_k")
    client.post("/api/social/follow/rishi_k", headers=lisa)  # Lisa asks to follow Rishi
    req = client.get("/api/social/requests", headers=rishi).json()["items"][0]
    client.post(f"/api/social/requests/{req['id']}/accept", headers=rishi)
    r = client.post("/api/social/follow/lisa_k", headers=rishi).json()  # follow back
    assert r["relationship"]["you_follow"] == "accepted"
    assert client.get("/api/social/requests", headers=lisa).json()["items"] == []
    following = client.get("/api/social/following", headers=rishi).json()["items"]
    assert following[0]["username"] == "lisa_k" and following[0]["status"] == "accepted"
    # Rishi taps the heart; Lisa accepts; both are close
    assert client.post("/api/social/close/lisa_k", headers=rishi).status_code == 201
    client.post("/api/social/close/rishi_k/accept", headers=lisa)
    assert client.get("/api/social/users/rishi_k", headers=lisa).json()["relationship"]["close"] is True


def test_following_back_someone_you_have_not_accepted_still_asks(client):
    from tests.test_community import user
    a = user(client, "ana_k")
    b = user(client, "ben_k2")
    client.post("/api/social/follow/ana_k", headers=b)  # pending, not accepted
    r = client.post("/api/social/follow/ben_k2", headers=a).json()
    assert r["relationship"]["you_follow"] == "pending"
