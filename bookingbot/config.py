"""Settings, read from environment variables (see .env.example)."""
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo

PACKAGE_DIR = Path(__file__).resolve().parent


def load_business(path: str | None = None) -> dict:
    """Load the business profile: name, opening hours and services."""
    path = path or os.getenv("BUSINESS_FILE") or str(PACKAGE_DIR / "business.json")
    with open(path, encoding="utf-8") as f:
        business = json.load(f)
    business["tz"] = ZoneInfo(business.get("timezone", "Europe/Istanbul"))
    return business


@dataclass
class Settings:
    # Vercel Postgres / Neon / Supabase set one of these; locally we fall back to SQLite.
    database_url: str = field(default_factory=lambda: os.getenv("DATABASE_URL")
                              or os.getenv("POSTGRES_URL") or "sqlite:///bookings.db")

    # WhatsApp Business Cloud API (Meta for Developers)
    wa_token: str = field(default_factory=lambda: os.getenv("WHATSAPP_TOKEN", ""))
    wa_phone_number_id: str = field(default_factory=lambda: os.getenv("WHATSAPP_PHONE_NUMBER_ID", ""))
    wa_verify_token: str = field(default_factory=lambda: os.getenv("WHATSAPP_VERIFY_TOKEN", ""))
    wa_app_secret: str = field(default_factory=lambda: os.getenv("WHATSAPP_APP_SECRET", ""))
    wa_api_version: str = field(default_factory=lambda: os.getenv("WHATSAPP_API_VERSION", "v21.0"))
    # Name of an approved template with 3 body variables: service, day, time (optional)
    wa_reminder_template: str = field(default_factory=lambda: os.getenv("WHATSAPP_REMINDER_TEMPLATE", ""))

    # Google Gemini (optional). Without a key the rule-based parser is used.
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    gemini_model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"))
    # Which prompt in prompts.py reads typed messages (v1, v2 or v3).
    prompt_version: str = field(default_factory=lambda: os.getenv("PROMPT_VERSION", "v3"))

    # Protects the owner dashboard; Vercel Cron sends CRON_SECRET as a Bearer token.
    admin_key: str = field(default_factory=lambda: os.getenv("ADMIN_KEY", ""))
    cron_secret: str = field(default_factory=lambda: os.getenv("CRON_SECRET", ""))


settings = Settings()
