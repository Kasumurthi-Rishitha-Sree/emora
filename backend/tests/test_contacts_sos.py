import re
import uuid

from app.services.email import SendResult
from tests.conftest import register


def _verify_from_email(client, fake_email, decline=False):
    link = re.search(r"/api/contacts/verify/(\S+)", fake_email.sent[-1]["text"]).group(1)
    return client.get(f"/api/contacts/verify/{link}" + ("?decline=1" if decline else ""))


def _add_contact(client, h, fake_email, email="friend@example.com", verify=True, **extra):
    r = client.post("/api/contacts", headers=h, json={"name": "Ravi", "email": email, **extra})
    assert r.status_code == 201, r.text
    if verify:
        page = _verify_from_email(client, fake_email)
        assert "trusted contact" in page.text
    return r.json()


def _sos(client, h, key=None, **body):
    return client.post("/api/sos/activate", headers={**h, "Idempotency-Key": key or str(uuid.uuid4())},
                       json=body or {"location_status": "denied"})


def test_contact_lifecycle_and_verification(client, auth, fake_email):
    c = client.post("/api/contacts", headers=auth, json={"name": "Ravi", "email": "Ravi@Example.com",
                                                         "relationship": "brother", "priority": 1}).json()
    assert c["verification_status"] == "pending" and c["will_receive_sos"] is False
    assert "Confirm:" in fake_email.sent[0]["text"] and "journal entries" in fake_email.sent[0]["text"]
    _verify_from_email(client, fake_email)
    lst = client.get("/api/contacts", headers=auth).json()
    assert lst["items"][0]["verification_status"] == "verified" and lst["never_shared"]
    # changing the email requires re-verification
    r = client.patch(f"/api/contacts/{c['id']}", headers=auth, json={"email": "new@example.com"})
    assert r.json()["verification_status"] == "pending"
    assert client.post("/api/contacts", headers=auth, json={"name": "X", "email": "new@example.com"}).status_code == 409
    assert client.delete(f"/api/contacts/{c['id']}", headers=auth).status_code == 204


def test_contact_decline_and_no_provider(client, auth, fake_email):
    _add_contact(client, auth, fake_email, verify=False)
    _verify_from_email(client, fake_email, decline=True)
    assert client.get("/api/contacts", headers=auth).json()["items"][0]["verification_status"] == "declined"
    fake_email.plan = [SendResult("not_sent", "none", error="No email provider is configured on the server.")]
    c = client.post("/api/contacts", headers=auth, json={"name": "Z", "email": "z@example.com"}).json()
    assert c["verification_status"] == "unverified" and "No email provider" in c["verification_error"]


def test_contacts_cross_user(client, auth, fake_email):
    c = _add_contact(client, auth, fake_email)
    h2, _ = register(client)
    assert client.get("/api/contacts", headers=h2).json()["items"] == []
    assert client.patch(f"/api/contacts/{c['id']}", headers=h2, json={"name": "hack"}).status_code == 404
    assert client.delete(f"/api/contacts/{c['id']}", headers=h2).status_code == 404


def test_sos_full_flow_with_location(client, auth, fake_email):
    client.patch("/api/users/me", headers=auth, json={"sos_message": "I need help, please call"})
    _add_contact(client, auth, fake_email)
    _add_contact(client, auth, fake_email, email="sis@example.com")
    _add_contact(client, auth, fake_email, email="off@example.com", notify_enabled=False)
    n_before = len(fake_email.sent)
    r = _sos(client, auth, location={"lat": 12.9716, "lng": 77.5946, "accuracy_m": 25}, location_status="granted")
    assert r.status_code == 201
    eid = r.json()["id"]
    ev = client.get(f"/api/sos/{eid}", headers=auth).json()
    assert ev["status"] == "sent"
    assert ev["summary"] == {"contacts": 2, "provider_accepted": 2, "failed": 0, "not_sent": 0, "pending": 0,
                             "delivery_confirmed": 0}  # accepted by provider, delivery NOT claimed
    assert "cannot be confirmed" in ev["status_text"]
    alerts = fake_email.sent[n_before:]
    assert {m["to"] for m in alerts} == {"friend@example.com", "sis@example.com"}
    assert "https://www.google.com/maps?q=12.971600,77.594600" in alerts[0]["text"]
    assert "I need help, please call" in alerts[0]["text"] and "112" in alerts[0]["text"]
    assert ev["location"]["map_url"].startswith("https://www.google.com/maps")


def test_sos_without_location_still_sends(client, auth, fake_email):
    _add_contact(client, auth, fake_email)
    r = _sos(client, auth, location_status="denied")
    ev = client.get(f"/api/sos/{r.json()['id']}", headers=auth).json()
    assert ev["status"] == "sent" and ev["location"] is None and ev["location_status"] == "denied"
    assert "Location: not available" in fake_email.sent[-1]["text"]


def test_sos_idempotency(client, auth, fake_email):
    _add_contact(client, auth, fake_email)
    n = len(fake_email.sent)
    key = str(uuid.uuid4())
    r1 = _sos(client, auth, key=key)
    r2 = _sos(client, auth, key=key)
    assert r1.status_code == 201 and r2.status_code == 200 and r2.json()["duplicate"] is True
    assert r1.json()["id"] == r2.json()["id"]
    r3 = _sos(client, auth)  # different key within 60 s -> same active event, no second email burst
    assert r3.json()["id"] == r1.json()["id"]
    assert len(fake_email.sent) - n == 1
    assert len(client.get("/api/sos/events", headers=auth).json()["items"]) == 1


def test_sos_no_contacts(client, auth, fake_email):
    r = _sos(client, auth)
    assert r.json()["status"] == "no_contacts" and r.json()["emergency_numbers"][0]["phone"] == "112"
    # unverified contacts never receive alerts
    _add_contact(client, auth, fake_email, verify=False)
    n = len(fake_email.sent)
    client.post(f"/api/sos/{r.json()['id']}/cancel", headers=auth)
    r = _sos(client, auth)
    assert r.json()["status"] == "no_contacts" and len(fake_email.sent) == n


def test_sos_email_failure_retry_and_report(client, auth, fake_email):
    _add_contact(client, auth, fake_email)
    _add_contact(client, auth, fake_email, email="b@example.com")
    fake_email.plan = [
        SendResult("failed", "fake", error="HTTP 503", transient=True),   # contact 1, try 1
        SendResult("provider_accepted", "fake", message_id="ok-1"),      # contact 1, try 2
        SendResult("failed", "fake", error="Provider rejected (HTTP 422)", transient=False),  # contact 2: permanent
    ]
    ev = client.get(f"/api/sos/{_sos(client, auth).json()['id']}", headers=auth).json()
    assert ev["status"] == "partially_sent"
    by = {n["contact_email"]: n for n in ev["notifications"]}
    assert by["friend@example.com"]["status"] == "provider_accepted" and by["friend@example.com"]["attempt_count"] == 2
    assert by["b@example.com"]["status"] == "failed" and by["b@example.com"]["attempt_count"] == 1
    assert "422" in by["b@example.com"]["last_error"]
    # user can retry only the failed alert
    r = client.post(f"/api/sos/{ev['id']}/retry", headers=auth)
    assert r.status_code == 200
    ev = client.get(f"/api/sos/{ev['id']}", headers=auth).json()
    assert ev["status"] == "sent"


def test_sos_all_fail_when_provider_down(client, auth, fake_email):
    _add_contact(client, auth, fake_email)
    fake_email.plan = [SendResult("failed", "fake", error="timeout", transient=True)] * 3
    ev = client.get(f"/api/sos/{_sos(client, auth).json()['id']}", headers=auth).json()
    assert ev["status"] == "failed" and ev["notifications"][0]["attempt_count"] == 3
    assert "could not be sent" in ev["status_text"]


def test_sos_cancel_and_resolve_followups(client, auth, fake_email):
    _add_contact(client, auth, fake_email)
    eid = _sos(client, auth).json()["id"]
    r = client.post(f"/api/sos/{eid}/cancel", headers=auth)
    assert r.json()["status"] == "cancelled" and r.json()["followups_queued"] == 1
    assert "cancelled" in fake_email.sent[-1]["subject"]
    assert client.post(f"/api/sos/{eid}/cancel", headers=auth).status_code == 409
    eid2 = _sos(client, auth).json()["id"]
    r = client.post(f"/api/sos/{eid2}/resolve", headers=auth)
    assert r.json()["status"] == "resolved" and "safe" in fake_email.sent[-1]["subject"]


def test_sos_requires_auth_key_and_isolation(client, auth, fake_email):
    assert client.post("/api/sos/activate", json={}).status_code == 401
    assert client.post("/api/sos/activate", headers=auth, json={}).status_code == 422  # no Idempotency-Key
    eid = _sos(client, auth).json()["id"]
    h2, _ = register(client)
    assert client.get(f"/api/sos/{eid}", headers=h2).status_code == 404
    assert client.post(f"/api/sos/{eid}/cancel", headers=h2).status_code == 404
    bad = client.post("/api/sos/activate", headers={**auth, "Idempotency-Key": str(uuid.uuid4())},
                      json={"location": {"lat": 200, "lng": 0}, "location_status": "granted"})
    assert bad.status_code == 422


def test_sos_does_not_need_gemini_or_maps(client, auth, fake_email, gemini_client, monkeypatch):
    from app.services import places
    gemini_client.default = None  # Gemini down

    def maps_down(*a, **k):
        raise places.PlacesError("down")
    monkeypatch.setattr(places, "search", maps_down)
    _add_contact(client, auth, fake_email)
    ev = client.get(f"/api/sos/{_sos(client, auth).json()['id']}", headers=auth).json()
    assert ev["status"] == "sent" and not gemini_client.calls
