from datetime import datetime

from tests.conftest import NOW


def test_welcome_lists_services(chat):
    reply = chat("hello")[0]
    assert "Haircut" in reply and "Beard trim" in reply


def test_book_exact_time(chat, store):
    assert "Shall I book it?" in chat("haircut tomorrow at 3pm")[0]
    assert chat("yes")[0].startswith("✅ Booked!")
    rows = store.upcoming_for_phone("905550000001", NOW)
    assert len(rows) == 1 and rows[0]["start_at"] == "2026-12-03T15:00:00"


def test_book_step_by_step_with_numbers(chat, store):
    chat("hi")
    assert "What day" in chat("2")[0]            # picks the 2nd service from the welcome list
    offer = chat("friday morning")[0]
    assert "1) Friday 04.12 09:00" in offer
    assert "Booked" in chat("2")[0]
    assert store.upcoming_for_phone("905550000001", NOW)[0]["service"] == "beard"


def test_taken_time_offers_nearest_free_times(chat, store):
    store.create_booking("other", None, "haircut", datetime(2026, 12, 3, 15, 0), 30, NOW)
    reply = chat("haircut tomorrow at 15:00")[0]
    assert "15:00" not in reply.split("\n", 1)[1]
    assert "14:30" in reply and "15:30" in reply


def test_saying_no_to_exact_time_shows_other_options(chat):
    chat("haircut tomorrow at 3pm")
    assert "Reply with a number" in chat("no")[0]


def test_closed_day(chat):
    assert "closed" in chat("haircut on sunday")[0]


def test_too_far_ahead(chat):
    assert "14 days" in chat("haircut on 30/12")[0]


def test_full_day_suggests_next_days(chat, store, business):
    day = datetime(2026, 12, 3)
    for slot in store.free_slots(day.date(), 30, NOW):
        store.create_booking("other", None, "haircut", slot, 30, NOW)
    reply = chat("haircut tomorrow")[0]
    assert "is full" in reply and "Friday 04.12 09:00" in reply


def test_slot_taken_while_choosing(chat, store):
    chat("haircut tomorrow at 3pm")
    store.create_booking("other", None, "haircut", datetime(2026, 12, 3, 15, 0), 30, NOW)
    assert "just taken" in chat("yes")[0]


def test_cancel_flow(chat, store):
    chat("haircut tomorrow at 3pm"); chat("yes")
    assert "Cancel Haircut" in chat("cancel")[0]
    assert "cancelled" in chat("yes")[0]
    assert store.upcoming_for_phone("905550000001", NOW) == []


def test_cancel_with_two_bookings_asks_which(chat, store):
    chat("haircut tomorrow at 3pm"); chat("yes")
    chat("beard on friday at 11:00"); chat("yes")
    assert "Which booking" in chat("cancel")[0]
    chat("2"); chat("yes")
    left = store.upcoming_for_phone("905550000001", NOW)
    assert [r["service"] for r in left] == ["haircut"]


def test_reschedule(chat, store):
    chat("haircut tomorrow at 3pm"); chat("yes")
    assert "new day" in chat("I need to change my appointment")[0]
    chat("friday at 10:00")
    assert "Changed" in chat("yes")[0]
    rows = store.upcoming_for_phone("905550000001", NOW)
    assert [r["start_at"] for r in rows] == ["2026-12-04T10:00:00"]


def test_turkish_conversation(chat):
    assert "Hangi hizmeti" in chat("Yarın randevu istiyorum")[0]
    reply = chat("saç kesimi saat 11")[0]
    assert "Rezerve edeyim mi" in reply
    assert "Randevunuz alındı" in chat("evet")[0]


def test_arabic_conversation(chat):
    assert "أحجزها" in chat("بدي احجز قص شعر بكرة الساعة ١١")[0]
    assert "تم الحجز" in chat("نعم")[0]


def test_short_reply_keeps_language(chat):
    chat("بدي احجز قص شعر بكرة")
    assert "تم الحجز" in chat("1")[0]


def test_handoff_to_owner(chat):
    assert "owner" in chat("can I talk to a real person")[0]
    assert chat("hello?") == []              # bot stays quiet, the owner answers
    assert "Haircut" in chat("menu")[0]      # back to the bot


def test_customers_do_not_share_state(chat):
    chat("haircut tomorrow at 3pm", phone="A")
    assert "Shall I book" not in chat("yes", phone="B")[0]


def test_two_numbers_pick_the_package(chat, store):
    chat("hi")
    assert "What day" in chat("1 and 2")[0]
    chat("tomorrow at 10:00")
    chat("yes")
    assert store.upcoming_for_phone("905550000001", NOW)[0]["service"] == "combo"


def test_unclear_service_answer_gets_a_hint(chat):
    chat("hi")
    assert "didn't get that" in chat("blue")[0]


def test_hello_mid_conversation_starts_over(chat):
    chat("hi")
    assert "booking assistant" in chat("hello")[0]
