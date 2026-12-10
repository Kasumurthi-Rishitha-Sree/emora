from datetime import datetime, timedelta, timezone

import jwt

from tests.conftest import register


def test_register_login_me_logout(client):
    r = client.post("/api/auth/register", json={"email": "Asha@Example.com", "password": "password123",
                                                "display_name": " Asha "})
    assert r.status_code == 201
    body = r.json()
    assert body["user"]["email"] == "asha@example.com"
    assert body["user"]["display_name"] == "Asha"
    assert "password" not in str(body).lower().replace("password_", "")
    h = {"Authorization": f"Bearer {body['access_token']}"}
    assert client.get("/api/auth/me", headers=h).json()["email"] == "asha@example.com"

    r = client.post("/api/auth/login", json={"email": "asha@example.com", "password": "password123"})
    assert r.status_code == 200 and r.json()["access_token"]
    assert client.post("/api/auth/logout", headers=h).status_code == 204


def test_duplicate_and_weak_password(client):
    register(client, email="dup@example.com")
    r = client.post("/api/auth/register", json={"email": "dup@example.com", "password": "password123",
                                                "display_name": "X"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "email_taken"
    r = client.post("/api/auth/register", json={"email": "new@example.com", "password": "short", "display_name": "X"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


def test_invalid_credentials(client):
    register(client, email="b@example.com")
    r = client.post("/api/auth/login", json={"email": "b@example.com", "password": "wrong-password"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "invalid_credentials"
    r = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "whatever1"})
    assert r.status_code == 401


def test_login_rate_limited(client):
    register(client, email="c@example.com")
    codes = [client.post("/api/auth/login", json={"email": "c@example.com", "password": "bad-password"}).status_code
             for _ in range(10)]
    assert 429 in codes


def test_protected_routes_need_token(client):
    for path in ["/api/dashboard", "/api/journal", "/api/checkins", "/api/contacts", "/api/insights", "/api/sos/events"]:
        r = client.get(path)
        assert r.status_code == 401, path
    r = client.get("/api/dashboard", headers={"Authorization": "Bearer not-a-token"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "session_expired"


def test_expired_token(client):
    _, user = register(client)
    expired = jwt.encode({"sub": user["id"], "typ": "access", "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
                         "test-secret-test-secret-test-secret-123", algorithm="HS256")
    r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "session_expired"


def test_preferences_export_and_delete(client):
    h, _ = register(client, email="d@example.com")
    r = client.patch("/api/users/me", headers=h, json={"timezone": "Asia/Kolkata", "nudges_enabled": False,
                                                       "sos_message": "Please call me"})
    assert r.status_code == 200 and r.json()["nudges_enabled"] is False
    assert client.patch("/api/users/me", headers=h, json={"timezone": "Mars/Base"}).status_code == 422
    client.post("/api/journal", headers=h, json={"title": "t", "content": "hello world", "status": "saved"})
    exp = client.get("/api/users/me/export", headers=h).json()
    assert exp["journal_entries"][0]["content"] == "hello world"
    assert client.request("DELETE", "/api/users/me", headers=h, json={"password": "nope"}).status_code == 403
    assert client.request("DELETE", "/api/users/me", headers=h, json={"password": "password123"}).status_code == 204
    assert client.get("/api/auth/me", headers=h).status_code == 401
    assert client.post("/api/auth/login", json={"email": "d@example.com", "password": "password123"}).status_code == 401
