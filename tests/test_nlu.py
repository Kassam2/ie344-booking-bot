from datetime import datetime

import pytest

from bookingbot.nlu import detect_lang, rule_parse

NOW = datetime(2026, 12, 2, 10, 0)  # Wednesday


@pytest.fixture
def parse(business):
    return lambda text: rule_parse(text, business, NOW)


@pytest.mark.parametrize("text, lang", [
    ("I want a haircut", "en"),
    ("Yarın randevu istiyorum", "tr"),
    ("Saç kesimi", "tr"),
    ("بدي احجز موعد", "ar"),
    ("14/12", None),
    ("2", None),
])
def test_detect_lang(text, lang):
    assert detect_lang(text) == lang


def test_full_english_request(parse):
    p = parse("Can I book a haircut tomorrow at 3pm?")
    assert p["intent"] == "book"
    assert p["service"] == "haircut"
    assert p["date"] == "2026-12-03"
    assert p["time"] == "15:00"


def test_longest_service_keyword_wins(parse):
    assert parse("haircut and beard on friday")["service"] == "combo"


def test_weekday_is_next_occurrence(parse):
    assert parse("saturday")["date"] == "2026-12-05"
    assert parse("next wednesday")["date"] == "2026-12-09"
    assert parse("wednesday")["date"] == "2026-12-02"


def test_turkish_request(parse):
    p = parse("Yarın akşam sakal tıraşı için randevu")
    assert (p["intent"], p["service"], p["date"], p["part"]) == ("book", "beard", "2026-12-03", "evening")


def test_arabic_request(parse):
    p = parse("بدي احجز قص شعر يوم السبت الساعة ٥")
    assert p["intent"] == "book"
    assert p["service"] == "haircut"
    assert p["date"] == "2026-12-05"
    assert p["time"] == "17:00"


@pytest.mark.parametrize("text, expected", [
    ("at 5", "17:00"),
    ("10:30", "10:30"),
    ("14.30", "14:30"),
    ("11am", "11:00"),
    ("saat 4", "16:00"),
    ("evening at 8", "20:00"),
])
def test_times(parse, text, expected):
    assert parse(text)["time"] == expected


def test_numeric_dates(parse):
    assert parse("14/12")["date"] == "2026-12-14"
    assert parse("14.12.2026 at 10:00")["date"] == "2026-12-14"
    assert parse("14.12.2026 at 10:00")["time"] == "10:00"
    assert parse("1/1")["date"] == "2027-01-01"  # already past this year -> next year


@pytest.mark.parametrize("text, intent", [
    ("2", "choice"), ("yes", "yes"), ("evet", "yes"), ("نعم", "yes"), ("no", "no"), ("hayır", "no"),
    ("cancel my appointment", "cancel"), ("randevumu iptal et", "cancel"), ("بدي الغي الحجز", "cancel"),
    ("can I change my booking", "reschedule"), ("when is my appointment", "list"),
    ("I want to talk to a real person", "human"), ("hello", "greet"), ("asdf", "unknown"),
])
def test_intents(parse, text, intent):
    assert parse(text)["intent"] == intent


class FakeResponse:
    def __init__(self, payload, status=200):
        self.status_code, self._payload, self.text = status, payload, "error"

    def json(self):
        return self._payload


def gemini_reply(obj):
    import json
    return FakeResponse({"candidates": [{"content": {"parts": [{"text": json.dumps(obj)}]}}]})


def test_llm_fills_gaps_and_fixes_service(business, monkeypatch):
    from bookingbot import nlu
    monkeypatch.setattr(nlu.settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(nlu.llm.httpx, "post", lambda *a, **k: gemini_reply(
        {"intent": "book", "service": "combo", "date": "2026-12-03", "time": "16:00", "lang": "en"}))
    p = nlu.parse("hair + beard tmrw around 4", business, NOW)
    assert (p["service"], p["date"], p["time"]) == ("combo", "2026-12-03", "16:00")


def test_llm_bad_values_are_ignored(business, monkeypatch):
    from bookingbot import nlu
    monkeypatch.setattr(nlu.settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(nlu.llm.httpx, "post", lambda *a, **k: gemini_reply(
        {"intent": "book", "service": "massage", "date": "next week", "time": "25:00"}))
    p = nlu.parse("haircut tomorrow", business, NOW)
    assert (p["service"], p["date"], p["time"]) == ("haircut", "2026-12-03", None)


def test_llm_failure_falls_back_to_rules(business, monkeypatch):
    from bookingbot import nlu
    monkeypatch.setattr(nlu.settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(nlu.llm.httpx, "post", lambda *a, **k: FakeResponse({}, status=429))
    assert nlu.parse("haircut at 3pm", business, NOW)["time"] == "15:00"
    assert "429" in nlu.last_llm_error


def test_complete_request_skips_the_model(business, monkeypatch):
    from bookingbot import nlu
    monkeypatch.setattr(nlu.settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(nlu.llm.httpx, "post", lambda *a, **k: pytest.fail("model should not be called"))
    assert nlu.parse("haircut tomorrow at 3pm", business, NOW)["time"] == "15:00"


@pytest.mark.parametrize("text, key, expected", [
    ("hair cut tomorow at 3", "date", "2026-12-03"),
    ("need a haricut fri", "service", "haircut"),
    ("tmrw morning", "date", "2026-12-03"),
    ("hair + beard thursday", "service", "combo"),
])
def test_typos_and_short_forms(parse, text, key, expected):
    assert parse(text)[key] == expected


def test_llm_service_name_is_mapped_to_id(business, monkeypatch):
    from bookingbot import nlu
    monkeypatch.setattr(nlu.settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(nlu.llm.httpx, "post", lambda *a, **k: gemini_reply({"intent": "book", "service": "Beard trim"}))
    assert nlu.parse("بدي ظبط دقني الجمعة", business, NOW)["service"] == "beard"
