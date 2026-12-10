import smtplib

import httpx
import pytest

from app.services import email as email_mod
from app.services import places
from app.services.recommendations import ACTIVITIES

OVERPASS = {"elements": [
    {"type": "node", "id": 1, "lat": 12.98, "lon": 77.60,
     "tags": {"name": "Mind Clinic", "healthcare": "psychiatrist", "phone": "+91 80 1234 5678",
              "addr:street": "MG Road", "addr:city": "Bengaluru"}},
    {"type": "way", "id": 2, "center": {"lat": 12.99, "lon": 77.61}, "tags": {"name": "City Hospital",
                                                                           "amenity": "hospital"}},
    {"type": "node", "id": 3, "lat": 12.97, "lon": 77.59, "tags": {"amenity": "clinic"}},  # unnamed -> dropped
]}


def test_support_search_parses_real_fields_only(client, auth, monkeypatch):
    places._cache.clear()
    orig = places.search_detailed
    monkeypatch.setattr(places, "search_detailed",
                        lambda lat, lng, r, k="all": orig(lat, lng, r, k, fetch=lambda q: OVERPASS))
    r = client.get("/api/support/search?lat=12.9716&lng=77.5946", headers=auth)
    assert r.status_code == 200
    res = r.json()["results"]
    assert [p["name"] for p in res] == ["Mind Clinic", "City Hospital"]  # nearest first, unnamed dropped
    assert res[0]["mental_health_specific"] is True and res[0]["distance_km"] < res[1]["distance_km"]
    assert res[0]["phone"] == "+91 80 1234 5678" and res[1]["phone"] is None  # missing stays missing
    assert res[0]["directions_url"].startswith("https://www.google.com/maps/dir/")
    assert "OpenStreetMap" in r.json()["source"]


def test_overpass_mirror_failover_and_radius(monkeypatch):
    places._cache.clear()
    tried = []

    def fake_post(url, data, timeout, headers):
        tried.append(url)
        if "overpass-api.de" in url:
            raise httpx.ReadTimeout("slow")
        assert '["amenity"="hospital"]' in data["data"] and "psychotherapist" not in data["data"]
        assert "around:" not in data["data"]  # cheap bounding-box query
        return httpx.Response(200, json=OVERPASS)
    monkeypatch.setattr(places.httpx, "post", fake_post)
    res = places.search(12.9716, 77.5946, 2, "hospitals")
    assert len(tried) == 2 and "mail.ru" in tried[1]
    assert all(p["distance_km"] <= 2.05 for p in res)
    far = places.search(12.9716, 77.5946, 1, "hospitals")
    assert [p["name"] for p in far] == []  # nothing within 1 km in the sample


def test_all_mirrors_down_is_reported(monkeypatch):
    places._cache.clear()

    def down(*a, **k):
        raise httpx.ConnectTimeout("x")
    monkeypatch.setattr(places.httpx, "post", down)
    monkeypatch.setattr(places.httpx, "get", down)
    monkeypatch.setattr(places.time, "sleep", lambda s: None)
    with pytest.raises(places.PlacesError, match="did not respond") as e:
        places.search(10.0, 76.0, 5, "all")
    assert "backup map search failed" in str(e.value)


def test_non_json_mirror_reply_is_described(monkeypatch):
    places._cache.clear()

    def html(url, data, timeout, headers):
        return httpx.Response(200, headers={"content-type": "text/html"},
                              text="<html><title>Too many requests</title></html>")
    monkeypatch.setattr(places.httpx, "post", html)
    with pytest.raises(places.PlacesError) as e:
        places._fetch_with_failover("q")
    assert "text/html" in str(e.value) and "Too many requests" in str(e.value)


NOMINATIM = {
    "hospital": [{"osm_type": "way", "osm_id": 11, "lat": "12.9800", "lon": "77.6000", "category": "amenity",
                  "type": "hospital", "name": "General Hospital", "address": {"road": "MG Road", "city": "Bengaluru"},
                  "extratags": {"phone": "+91 80 0000 0000"}}],
    "psychiatrist": [{"osm_type": "node", "osm_id": 12, "lat": "12.9720", "lon": "77.5950", "category": "office",
                      "type": "yes", "name": "Calm Mind Psychiatry Centre", "extratags": {}},
                     {"osm_type": "node", "osm_id": 13, "lat": "12.9721", "lon": "77.5951", "category": "shop",
                      "type": "bakery", "name": "Sunrise Bakery", "extratags": {}}],
}


def test_falls_back_to_nominatim_when_overpass_down(client, auth, monkeypatch):
    places._cache.clear()

    def overpass_down(q):
        raise places.PlacesError("Map data services did not respond (overpass-api.de: ReadTimeout).")
    orig = places.search_detailed
    monkeypatch.setattr(places, "search_detailed", lambda lat, lng, r, k="all": orig(
        lat, lng, r, k, fetch=overpass_down, fallback_fetch=lambda term, box: NOMINATIM.get(term, [])))
    r = client.get("/api/support/search?lat=12.9716&lng=77.5946&radius_km=5&kind=all", headers=auth)
    assert r.status_code == 200
    body = r.json()
    names = [p["name"] for p in body["results"]]
    assert names == ["Calm Mind Psychiatry Centre", "General Hospital"]  # nearest first; bakery dropped
    assert body["results"][0]["mental_health_specific"] is True
    assert body["results"][1]["category"] == "Hospital" and body["results"][1]["phone"] == "+91 80 0000 0000"
    assert "Nominatim" in body["source"]

    places._cache.clear()
    r = client.get("/api/support/search?lat=12.9716&lng=77.5946&radius_km=5&kind=hospitals", headers=auth)
    assert [p["name"] for p in r.json()["results"]] == ["General Hospital"]


def test_support_search_failure_is_honest(client, auth, monkeypatch):
    def down(*a, **k):
        raise places.PlacesError("Map data service returned HTTP 504.")
    monkeypatch.setattr(places, "search_detailed", down)
    r = client.get("/api/support/search?lat=12.9&lng=77.5", headers=auth)
    assert r.status_code == 502 and "504" in r.json()["error"]["message"]
    assert r.json()["error"]["details"]["helplines"][0]["phone"] == "112"


def test_pdf_report_valid_and_user_scoped(client, auth):
    client.post("/api/checkins", headers=auth, json={"emotions": ["calm"], "intensity": 2})
    r = client.get("/api/reports/pdf?days=7", headers=auth)
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF") and b"%%EOF" in r.content[-64:]
    assert client.get("/api/reports/pdf").status_code == 401


def test_recommendations_and_nudge_rules(client, auth):
    r = client.get("/api/recommendations", headers=auth).json()
    assert r["has_personal_context"] is False and all(i["basis"] == "general" for i in r["items"])
    assert "water" in {a["activity_id"].split("_")[-1] for a in r["catalog"]}  # suggestion only, no tracking
    assert client.get("/api/recommendations/nudge", headers=auth).json()["nudge"] is None  # no signal, no nudge
    client.patch("/api/users/me", headers=auth, json={"quiet_hours_start": 0, "quiet_hours_end": 0})
    client.post("/api/checkins", headers=auth, json={"emotions": ["anxious"], "intensity": 4})
    r = client.get("/api/recommendations", headers=auth).json()
    assert r["items"][0]["basis"] == "personal" and "anxious (4/5)" in r["items"][0]["reason"]
    n = client.get("/api/recommendations/nudge", headers=auth).json()
    assert n["nudge"] is not None
    # cooldown: no second nudge right away
    assert client.get("/api/recommendations/nudge", headers=auth).json()["reason"] == "cooldown"
    aid = n["nudge"]["activity_id"]
    assert client.post("/api/interventions", headers=auth,
                       json={"activity_id": aid, "action": "dismissed", "source": "nudge"}).status_code == 201
    assert aid in client.get("/api/recommendations", headers=auth).json()["skipped"]
    assert client.post("/api/interventions", headers=auth,
                       json={"activity_id": "hydration_tracker", "action": "started"}).status_code == 422
    client.patch("/api/users/me", headers=auth, json={"nudges_enabled": False})
    assert client.get("/api/recommendations/nudge", headers=auth).json()["reason"] == "nudges are turned off"


def test_no_water_tracking_feature():
    assert "drink_water" in ACTIVITIES and ACTIVITIES["drink_water"]["category"] == "simple_care"
    from app import models
    assert not any("water" in t or "hydration" in t for t in models.Base.metadata.tables)


# ---------------- email providers (no real network) ----------------

def test_resend_provider_statuses(monkeypatch):
    p = email_mod.ResendProvider("key", "EMORA <alerts@example.com>", 5)
    calls = []

    def fake_post(url, json, timeout, headers):
        calls.append((url, json, headers))
        return httpx.Response(200, json={"id": "re_123"})
    monkeypatch.setattr(email_mod.httpx, "post", fake_post)
    r = p.send("a@example.com", "s", "t", reply_to="u@example.com")
    assert r.status == "provider_accepted" and r.message_id == "re_123"
    assert calls[0][2]["Authorization"] == "Bearer key" and calls[0][1]["reply_to"] == "u@example.com"
    monkeypatch.setattr(email_mod.httpx, "post", lambda *a, **k: httpx.Response(429, json={"message": "slow down"}))
    r = p.send("a@example.com", "s", "t")
    assert r.status == "failed" and r.transient is True
    monkeypatch.setattr(email_mod.httpx, "post", lambda *a, **k: httpx.Response(422, json={"message": "bad from"}))
    assert p.send("a@example.com", "s", "t").transient is False

    def timeout(*a, **k):
        raise httpx.ReadTimeout("t")
    monkeypatch.setattr(email_mod.httpx, "post", timeout)
    r = p.send("a@example.com", "s", "t")
    assert r.status == "failed" and r.transient is True


def test_brevo_provider_statuses(monkeypatch):
    p = email_mod.BrevoProvider("key", "EMORA <me@gmail.com>", 5)
    calls = []

    def fake_post(url, json, timeout, headers):
        calls.append((url, json, headers))
        return httpx.Response(201, json={"messageId": "<abc@smtp-relay>"})
    monkeypatch.setattr(email_mod.httpx, "post", fake_post)
    r = p.send("a@example.com", "s", "t", reply_to="u@example.com")
    assert r.status == "provider_accepted" and r.message_id == "<abc@smtp-relay>"
    url, body, headers = calls[0]
    assert url == "https://api.brevo.com/v3/smtp/email" and headers["api-key"] == "key"
    assert body["sender"] == {"name": "EMORA", "email": "me@gmail.com"} and body["to"] == [{"email": "a@example.com"}]
    assert body["replyTo"] == {"email": "u@example.com"} and body["textContent"] == "t"
    monkeypatch.setattr(email_mod.httpx, "post", lambda *a, **k: httpx.Response(400, json={"message": "sender not valid"}))
    r = p.send("a@example.com", "s", "t")
    assert r.status == "failed" and not r.transient and "sender not valid" in r.error
    monkeypatch.setattr(email_mod.httpx, "post", lambda *a, **k: httpx.Response(503, json={}))
    assert p.send("a@example.com", "s", "t").transient is True


def test_smtp_provider_statuses(monkeypatch):
    class FakeSMTP:
        mode = "ok"

        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def starttls(self):
            pass

        def login(self, u, p):
            if FakeSMTP.mode == "auth":
                raise smtplib.SMTPAuthenticationError(535, b"bad")

        def send_message(self, msg):
            if FakeSMTP.mode == "disconnect":
                raise smtplib.SMTPServerDisconnected("gone")
            return {}
    monkeypatch.setattr(email_mod.smtplib, "SMTP", FakeSMTP)
    p = email_mod.SmtpProvider("smtp.gmail.com", 587, "me@gmail.com", "app-pass", "me@gmail.com", True, 5)
    assert p.send("a@example.com", "s", "t").status == "provider_accepted"
    FakeSMTP.mode = "auth"
    r = p.send("a@example.com", "s", "t")
    assert r.status == "failed" and "SMTP login failed" in r.error and r.transient is False
    FakeSMTP.mode = "disconnect"
    assert p.send("a@example.com", "s", "t").transient is True


def test_provider_selection(monkeypatch):
    from app.core.config import get_settings
    get_settings.cache_clear()
    monkeypatch.setenv("EMAIL_PROVIDER", "resend")
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    assert email_mod.build_provider().name == "none"  # incomplete config -> honest "none"
    monkeypatch.setenv("RESEND_API_KEY", "k")
    monkeypatch.setenv("EMAIL_FROM", "x@example.com")
    get_settings.cache_clear()
    assert email_mod.build_provider().name == "resend"
    monkeypatch.setenv("EMAIL_PROVIDER", "console")
    get_settings.cache_clear()
    r = email_mod.build_provider().send("a@example.com", "s", "t")
    assert r.status == "not_sent"  # console mode never claims delivery
    get_settings.cache_clear()


@pytest.mark.parametrize("text,flag", [("I want to die", "self_harm"), ("thinking about suicide", "self_harm"),
                                       ("I'm not safe at home", "immediate_danger"),
                                       ("this exam is killing me lol", None), ("I'm fine", None)])
def test_safety_screen(text, flag):
    from app.services.safety import screen
    assert screen(text) == flag


def test_health(client):
    h = client.get("/health").json()
    assert h["database"] == "ok" and h["voice_emotion_model"] == "not_available"
    assert h["stress_evaluator_v2"] == "not_available"
    assert "key" not in str(h).lower() or "api_key" not in str(h).lower()
