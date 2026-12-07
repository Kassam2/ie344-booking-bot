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

    Returns [{"phone": "90555...", "name": "Ali", "text": "...", "payload": None, "id": "wamid..."}].
    A tapped button or list row gives its id as `payload`. Status updates
    (sent/delivered/read) and other message types are ignored.
    """
    found = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            names = {c.get("wa_id"): c.get("profile", {}).get("name") for c in value.get("contacts", [])}
            for msg in value.get("messages", []):
                text = payload = None
                if msg.get("type") == "text":
                    text = msg["text"]["body"]
                elif msg.get("type") == "interactive":
                    reply = msg["interactive"].get("button_reply") or msg["interactive"].get("list_reply") or {}
                    payload = reply.get("id")
                else:
                    continue
                found.append({"phone": msg["from"], "name": names.get(msg["from"]), "text": text,
                              "payload": payload, "id": msg.get("id")})
    return found


def _post(message: dict) -> bool:
    if not (settings.wa_token and settings.wa_phone_number_id):
        log.info("WhatsApp not configured; would send: %s", message)
        return False
    url = f"https://graph.facebook.com/{settings.wa_api_version}/{settings.wa_phone_number_id}/messages"
    try:
        r = httpx.post(url, timeout=10, headers={"Authorization": f"Bearer {settings.wa_token}"},
                       json={"messaging_product": "whatsapp", **message})
        r.raise_for_status()
        return True
    except httpx.HTTPError as e:
        log.error("WhatsApp send failed: %s", e)
        return False


def send_text(to: str, body: str) -> bool:
    return _post({"to": to, "type": "text", "text": {"body": body}})


def build_interactive(to: str, text: str, buttons: list, list_label: str = "Choose") -> dict:
    """Up to 3 short options become reply buttons; more become a list (max 10 rows).
    Limits from Meta: button title 20 chars, row title 24, row description 72."""
    if len(buttons) <= 3 and all(len(b.title) <= 20 for b in buttons) and not any(b.description for b in buttons):
        action = {"buttons": [{"type": "reply", "reply": {"id": b.id, "title": b.title}} for b in buttons]}
        kind = "button"
    else:
        rows = []
        for b in buttons[:10]:
            row = {"id": b.id, "title": b.title[:24]}
            if b.description:
                row["description"] = b.description[:72]
            rows.append(row)
        action = {"button": list_label[:20], "sections": [{"rows": rows}]}
        kind = "list"
    return {"to": to, "type": "interactive",
            "interactive": {"type": kind, "body": {"text": text[:1024]}, "action": action}}


def send_reply(to: str, reply, list_label: str = "Choose") -> bool:
    """Send a bot Reply (text plus optional buttons)."""
    if not reply.buttons:
        return send_text(to, reply.text)
    return _post(build_interactive(to, reply.text, reply.buttons, list_label))


def send_template(to: str, template: str, language: str, params: list[str]) -> bool:
    """Send an approved message template.

    WhatsApp only allows free text within 24 hours of the customer's last message,
    so reminders for bookings made earlier must use a template approved by Meta.
    """
    return _post({"to": to, "type": "template", "template": {
        "name": template,
        "language": {"code": language},
        "components": [{"type": "body", "parameters": [{"type": "text", "text": p} for p in params]}],
    }})
