"""WhatsApp Business Cloud API: reading webhooks and sending messages."""
import hashlib
import hmac
import logging

import httpx

from .config import settings

log = logging.getLogger(__name__)


def signature_ok(body: bytes, header: str | None) -> bool:
    """Check Meta's X-Hub-Signature-256 header. Skipped when no app secret is configured."""
    if not settings.wa_app_secret:
        return True
    if not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(settings.wa_app_secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("sha256="))


def extract_messages(payload: dict) -> list[dict]:
    """Pull incoming text messages out of a webhook payload.

    Returns [{"phone": "90555...", "name": "Ali", "text": "...", "id": "wamid..."}].
    Status updates (sent/delivered/read) and non-text messages are ignored.
    """
    found = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            names = {c.get("wa_id"): c.get("profile", {}).get("name") for c in value.get("contacts", [])}
            for msg in value.get("messages", []):
                if msg.get("type") == "text":
                    text = msg["text"]["body"]
                elif msg.get("type") == "interactive":
                    reply = msg["interactive"].get("button_reply") or msg["interactive"].get("list_reply") or {}
                    text = reply.get("title", "")
                else:
                    continue
                found.append({"phone": msg["from"], "name": names.get(msg["from"]), "text": text,
                              "id": msg.get("id")})
    return found


def send_text(to: str, body: str) -> bool:
    if not (settings.wa_token and settings.wa_phone_number_id):
        log.info("WhatsApp not configured; would send to %s: %s", to, body)
        return False
    url = f"https://graph.facebook.com/{settings.wa_api_version}/{settings.wa_phone_number_id}/messages"
    try:
        r = httpx.post(url, timeout=10, headers={"Authorization": f"Bearer {settings.wa_token}"}, json={
            "messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": body},
        })
        r.raise_for_status()
        return True
    except httpx.HTTPError as e:
        log.error("WhatsApp send failed: %s", e)
        return False


def send_template(to: str, template: str, language: str, params: list[str]) -> bool:
    """Send an approved message template.

    WhatsApp only allows free text within 24 hours of the customer's last message,
    so reminders for bookings made earlier must use a template approved by Meta.
    """
    if not (settings.wa_token and settings.wa_phone_number_id):
        log.info("WhatsApp not configured; would send template %s to %s", template, to)
        return False
    url = f"https://graph.facebook.com/{settings.wa_api_version}/{settings.wa_phone_number_id}/messages"
    try:
        r = httpx.post(url, timeout=10, headers={"Authorization": f"Bearer {settings.wa_token}"}, json={
            "messaging_product": "whatsapp", "to": to, "type": "template",
            "template": {
                "name": template,
                "language": {"code": language},
                "components": [{"type": "body", "parameters": [{"type": "text", "text": p} for p in params]}],
            },
        })
        r.raise_for_status()
        return True
    except httpx.HTTPError as e:
        log.error("WhatsApp template send failed: %s", e)
        return False
