import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from bookingbot import whatsapp
from bookingbot.config import Settings
from bookingbot.web import create_app
from tests.conftest import NOW, fresh_db_url


@pytest.fixture
def settings(tmp_path, monkeypatch):
    s = Settings(database_url=fresh_db_url(tmp_path), wa_verify_token="verify-me",
                 wa_app_secret="app-secret", admin_key="owner-key", cron_secret="cron-secret",
                 wa_token="token", wa_phone_number_id="123")
    monkeypatch.setattr(whatsapp, "settings", s)
    return s


@pytest.fixture
def sent(monkeypatch):
    """Capture outgoing WhatsApp messages (as (to, text, buttons)) instead of calling Meta."""
    out = []
    monkeypatch.setattr(whatsapp, "send_text", lambda to, body: out.append((to, body, [])) or True)
    monkeypatch.setattr(whatsapp, "send_reply",
                        lambda to, reply, label="": out.append((to, reply.text, [b.id for b in reply.buttons])) or True)
    return out


@pytest.fixture
def client(settings):
    return TestClient(create_app(settings, clock=lambda: NOW))


def webhook_payload(text, msg_id="wamid.1", phone="905551112233"):
    return {"entry": [{"changes": [{"value": {
        "contacts": [{"wa_id": phone, "profile": {"name": "Ali"}}],
        "messages": [{"from": phone, "id": msg_id, "type": "text", "text": {"body": text}}],
    }}]}]}


def webhook_tap(button_id, msg_id, phone="905551112233", kind="button_reply"):
    return {"entry": [{"changes": [{"value": {
        "contacts": [{"wa_id": phone, "profile": {"name": "Ali"}}],
        "messages": [{"from": phone, "id": msg_id, "type": "interactive",
                      "interactive": {"type": kind, kind: {"id": button_id, "title": "x"}}}],
    }}]}]}


def post_signed(client, payload, secret="app-secret"):
    body = json.dumps(payload).encode()
    sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return client.post("/webhook", content=body,
                       headers={"Content-Type": "application/json", "X-Hub-Signature-256": sig})


def test_pages_load(client):
    assert client.get("/").status_code == 200
    assert client.get("/admin").status_code == 200
    assert client.get("/static/chat.js").status_code == 200
    assert client.get("/api/health").json()["ok"] is True


def test_webhook_verification(client):
    ok = client.get("/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "verify-me",
                                        "hub.challenge": "42"})
    assert ok.status_code == 200 and ok.text == "42"
    bad = client.get("/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "nope",
                                         "hub.challenge": "42"})
    assert bad.status_code == 403


def test_webhook_rejects_bad_signature(client, sent):
    assert post_signed(client, webhook_payload("hi"), secret="wrong").status_code == 401
    assert sent == []


def test_webhook_books_over_whatsapp(client, sent):
    post_signed(client, webhook_payload("hi", "wamid.1"))
    assert sent[-1][2] == ["book", "mine", "human"]
    post_signed(client, webhook_tap("book", "wamid.2"))
    post_signed(client, webhook_tap("svc:haircut", "wamid.3", kind="list_reply"))
    post_signed(client, webhook_tap("ok:2026-12-03T15:00:00", "wamid.4"))
    assert sent[-1][0] == "905551112233"
    assert "Booked" in sent[-1][1]
    rows = client.get("/api/bookings", headers={"X-Admin-Key": "owner-key"}).json()
    assert rows[0]["name"] == "Ali" and rows[0]["start_at"] == "2026-12-03T15:00:00"


def test_duplicate_webhook_is_handled_once(client, sent):
    post_signed(client, webhook_payload("hello", "wamid.same"))
    post_signed(client, webhook_payload("hello", "wamid.same"))
    assert len(sent) == 1


def test_status_updates_are_ignored(client, sent):
    payload = {"entry": [{"changes": [{"value": {"statuses": [{"status": "read"}]}}]}]}
    assert post_signed(client, payload).status_code == 200
    assert sent == []


def test_web_demo_chat(client):
    r = client.post("/api/chat", json={"session": "test1", "payload": "menu"}).json()
    assert [b["id"] for b in r["replies"][0]["buttons"]] == ["book", "mine", "human"]
    r = client.post("/api/chat", json={"session": "test1", "text": "haircut tomorrow at 3pm"}).json()
    assert r["replies"][0]["buttons"][0]["id"] == "ok:2026-12-03T15:00:00"
    assert client.post("/api/chat", json={"session": "bad session!", "text": "x"}).status_code == 422
    assert client.post("/api/chat", json={"session": "test1"}).status_code == 422


def test_whatsapp_message_shapes():
    from bookingbot.bot import Button
    few = whatsapp.build_interactive("1", "Hi", [Button("book", "Book"), Button("mine", "My bookings")])
    assert few["interactive"]["type"] == "button"
    many = whatsapp.build_interactive("1", "Pick", [Button(f"t{i}", f"{i}:00") for i in range(10)])
    assert many["interactive"]["type"] == "list"
    assert len(many["interactive"]["action"]["sections"][0]["rows"]) == 10
    with_desc = whatsapp.build_interactive("1", "Which?", [Button("svc:a", "Haircut", "30 min · 300 TL")])
    assert with_desc["interactive"]["action"]["sections"][0]["rows"][0]["description"] == "30 min · 300 TL"


def test_admin_needs_key(client):
    assert client.get("/api/bookings").status_code == 401
    assert client.get("/api/bookings", headers={"X-Admin-Key": "wrong"}).status_code == 401


def test_admin_can_cancel(client):
    client.post("/api/chat", json={"session": "test1", "text": "haircut tomorrow at 3pm"})
    client.post("/api/chat", json={"session": "test1", "payload": "ok:2026-12-03T15:00:00"})
    h = {"X-Admin-Key": "owner-key"}
    booking = client.get("/api/bookings", headers=h).json()[0]
    assert client.post(f"/api/bookings/{booking['id']}/cancel", headers=h).json() == {"ok": True}
    assert client.get("/api/bookings", headers=h).json() == []


def test_reminder_cron(client, sent):
    post_signed(client, webhook_payload("haircut tomorrow at 11am", "wamid.1"))
    post_signed(client, webhook_payload("yes", "wamid.2"))
    sent.clear()
    assert client.get("/api/cron/reminders").status_code == 401
    auth = {"Authorization": "Bearer cron-secret"}
    assert client.get("/api/cron/reminders", headers=auth).json() == {"sent": 1}
    assert "Reminder" in sent[0][1]
    assert client.get("/api/cron/reminders", headers=auth).json() == {"sent": 0}  # not sent twice
