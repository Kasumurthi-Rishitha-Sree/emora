import asyncio

from app.routers.live import make_ticket, read_ticket
from app.services.live import Broker


def test_broker_delivers_across_threads_and_tracks_presence():
    async def run():
        b = Broker()
        sub = b.subscribe("u1")
        assert b.online("u1") and not b.online("u2")
        await asyncio.to_thread(b.publish, "u1", {"type": "message", "from": "asha"})
        ev = await asyncio.wait_for(sub.queue.get(), 1)
        b.unsubscribe(sub)
        return ev, b.online("u1")
    ev, still_online = asyncio.run(run())
    assert ev == {"type": "message", "from": "asha"} and still_online is False


def test_tickets_are_short_lived_and_typed(client, auth):
    t = client.post("/api/live/ticket", headers=auth).json()
    assert t["expires_in"] == 60 and read_ticket(t["ticket"])
    assert read_ticket("not-a-ticket") is None
    assert client.get("/api/live/stream", params={"ticket": "x" * 20}).status_code == 401
    assert read_ticket(make_ticket("abc")) == "abc"


def test_presence_and_typing_only_for_close_friends(client, auth):
    other = client.post("/api/auth/register", json={"email": "z@example.com", "password": "password123",
                                                    "display_name": "Zed", "username": "zed_one"}).json()
    r = client.get("/api/live/presence", headers=auth, params={"usernames": "zed_one"})
    assert r.json()["online"] == {}  # not close friends: nothing is revealed
    assert client.post("/api/live/typing", headers=auth, json={"username": "zed_one"}).status_code == 204
    assert other["access_token"]
