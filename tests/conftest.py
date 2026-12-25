import os
from datetime import datetime

import pytest

from bookingbot.config import load_business
from bookingbot.db import Database
from bookingbot.store import Store

# Wednesday 2 Dec 2026, 10:00 — every test runs at this "now"
NOW = datetime(2026, 12, 2, 10, 0)


def fresh_db_url(tmp_path) -> str:
    """SQLite by default; set TEST_DATABASE_URL to run the same tests on Postgres."""
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        return f"sqlite:///{tmp_path / 'test.db'}"
    import psycopg
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS bookings, sessions, processed_messages")
    return url


@pytest.fixture
def business():
    biz = load_business()
    biz.pop("reply_language", None)  # most tests check all three languages
    return biz


@pytest.fixture
def store(tmp_path, business):
    return Store(Database(fresh_db_url(tmp_path)), business)


@pytest.fixture
def bot(store, business):
    from bookingbot.bot import Bot
    return Bot(store, business)


@pytest.fixture
def chat(bot):
    """chat("text") -> list of replies, as customer +905550000001 at NOW."""
    def send(text, phone="905550000001", now=NOW):
        return bot.handle(phone, text, now)
    return send
