from datetime import datetime

from tests.conftest import NOW

PHONE = "905550000001"


def ids(replies):
    return [b.id for b in replies[-1].buttons]


def test_menu_has_three_buttons(bot):
    replies = bot.handle(PHONE, "hello", NOW)
    assert ids(replies) == ["book", "mine", "human"]


def test_book_by_tapping(bot, store):
    bot.handle(PHONE, now=NOW, payload="book")
    assert "svc:beard" in ids(bot.handle(PHONE, now=NOW, payload="book"))
    days = ids(bot.handle(PHONE, now=NOW, payload="svc:beard"))
    assert days[0] == "day:2026-12-02" and "day:2026-12-06" not in days  # Sunday closed
    times = ids(bot.handle(PHONE, now=NOW, payload="day:2026-12-03"))
    assert times[0] == "time:2026-12-03T09:00:00"
    assert times[-2].startswith("later:") and times[-1] == "svc:beard"
    confirm = bot.handle(PHONE, now=NOW, payload="time:2026-12-03T09:00:00")
    assert "200 TL" in confirm[0].text
    done = bot.handle(PHONE, now=NOW, payload="ok:2026-12-03T09:00:00")
    assert done[0].text.startswith("✅ Booked!")
    rows = store.upcoming_for_phone(PHONE, NOW)
    assert [(r["service"], r["start_at"]) for r in rows] == [("beard", "2026-12-03T09:00:00")]


def test_typed_numbers_pick_buttons(bot, store):
    for msg in ["hi", "1", "2", "2", "1", "yes"]:  # book, beard, tomorrow, 09:00, confirm
        bot.handle(PHONE, msg, NOW)
    assert store.upcoming_for_phone(PHONE, NOW)[0]["start_at"] == "2026-12-03T09:00:00"


def test_two_numbers_pick_the_package(bot):
    bot.handle(PHONE, now=NOW, payload="book")
    assert "Haircut + beard" in bot.handle(PHONE, "1 and 2", NOW)[0].text


def test_later_times(bot):
    bot.handle(PHONE, now=NOW, payload="svc:haircut")
    later = ids(bot.handle(PHONE, now=NOW, payload="later:2026-12-03T12:30:00"))
    assert later[0] == "time:2026-12-03T13:00:00"


def test_typed_shortcut_jumps_to_confirm(bot):
    replies = bot.handle(PHONE, "haircut tomorrow at 3pm", NOW)
    assert ids(replies)[0] == "ok:2026-12-03T15:00:00"
    assert "Booked" in bot.handle(PHONE, "yes", NOW)[0].text


def test_typed_shortcut_with_part_of_day(bot):
    replies = bot.handle(PHONE, "beard on friday evening", NOW)
    assert ids(replies)[0] == "time:2026-12-04T17:00:00"


def test_typed_date_without_service_asks_service_then_keeps_date(bot):
    assert "svc:haircut" in ids(bot.handle(PHONE, "tomorrow at 11", NOW))
    assert ids(bot.handle(PHONE, now=NOW, payload="svc:haircut"))[0] == "ok:2026-12-03T11:00:00"


def test_taken_time_is_not_offered(bot, store):
    store.create_booking("other", None, "haircut", datetime(2026, 12, 3, 9, 0), 30, NOW)
    bot.handle(PHONE, now=NOW, payload="svc:haircut")
    assert "time:2026-12-03T09:00:00" not in ids(bot.handle(PHONE, now=NOW, payload="day:2026-12-03"))


def test_slot_taken_before_confirm(bot, store):
    bot.handle(PHONE, now=NOW, payload="svc:haircut")
    bot.handle(PHONE, now=NOW, payload="time:2026-12-03T09:00:00")
    store.create_booking("other", None, "haircut", datetime(2026, 12, 3, 9, 0), 30, NOW)
    replies = bot.handle(PHONE, now=NOW, payload="ok:2026-12-03T09:00:00")
    assert "just taken" in replies[0].text
    assert "time:2026-12-03T09:00:00" not in ids(replies)


def test_full_day_shows_other_days(bot, store):
    for slot in store.free_slots(datetime(2026, 12, 3).date(), 30, NOW):
        store.create_booking("other", None, "haircut", slot, 30, NOW)
    bot.handle(PHONE, now=NOW, payload="svc:haircut")
    replies = bot.handle(PHONE, now=NOW, payload="day:2026-12-03")
    assert "is full" in replies[0].text
    assert "day:2026-12-03" not in ids(replies)


def test_old_or_fake_buttons_are_rejected(bot):
    for payload in ["day:2026-12-06", "day:2027-05-01", "ok:2026-12-01T09:00:00", "svc:massage", "bk:999", "zzz"]:
        bot.handle(PHONE, now=NOW, payload="svc:haircut")
        assert "no longer available" in bot.handle(PHONE, now=NOW, payload=payload)[0].text


def book(bot, when="2026-12-03T15:00:00", service="haircut", phone=PHONE):
    bot.handle(phone, now=NOW, payload=f"svc:{service}")
    return bot.handle(phone, now=NOW, payload=f"ok:{when}")


def test_my_bookings_cancel(bot, store):
    book(bot)
    bid = store.upcoming_for_phone(PHONE, NOW)[0]["id"]
    assert ids(bot.handle(PHONE, now=NOW, payload="mine"))[0] == f"bk:{bid}"
    assert ids(bot.handle(PHONE, now=NOW, payload=f"bk:{bid}"))[:2] == [f"cancel:{bid}", f"move:{bid}"]
    assert "Cancelled" in bot.handle(PHONE, now=NOW, payload=f"cancel:{bid}")[0].text
    assert store.upcoming_for_phone(PHONE, NOW) == []


def test_typed_cancel_opens_my_bookings(bot):
    book(bot)
    assert "Your bookings" in bot.handle(PHONE, "I want to cancel", NOW)[0].text


def test_cannot_touch_someone_elses_booking(bot, store):
    book(bot, phone="someone-else")
    bid = store.upcoming_for_phone("someone-else", NOW)[0]["id"]
    assert "no longer available" in bot.handle(PHONE, now=NOW, payload=f"cancel:{bid}")[0].text
    assert len(store.upcoming_for_phone("someone-else", NOW)) == 1


def test_change_time(bot, store):
    book(bot, "2026-12-03T15:00:00")
    bid = store.upcoming_for_phone(PHONE, NOW)[0]["id"]
    bot.handle(PHONE, now=NOW, payload=f"move:{bid}")
    times = ids(bot.handle(PHONE, now=NOW, payload="later:2026-12-03T14:30:00"))
    assert times[0] == "time:2026-12-03T15:00:00"  # own old time still offered
    assert "Changed" in bot.handle(PHONE, now=NOW, payload="ok:2026-12-03T15:30:00")[0].text
    rows = store.upcoming_for_phone(PHONE, NOW)
    assert [r["start_at"] for r in rows] == ["2026-12-03T15:30:00"]


def test_change_to_overlapping_longer_service(bot, store):
    book(bot, "2026-12-03T15:00:00", service="combo")
    bid = store.upcoming_for_phone(PHONE, NOW)[0]["id"]
    bot.handle(PHONE, now=NOW, payload=f"move:{bid}")
    assert "Changed" in bot.handle(PHONE, now=NOW, payload="ok:2026-12-03T15:30:00")[0].text


def test_turkish(bot):
    assert "Randevu al" in [b.title for b in bot.handle(PHONE, "merhaba", NOW)[0].buttons]
    replies = bot.handle(PHONE, "yarın saat 11 saç kesimi", NOW)
    assert "onaylayın" in replies[0].text
    assert "Randevunuz alındı" in bot.handle(PHONE, "evet", NOW)[0].text


def test_arabic(bot):
    replies = bot.handle(PHONE, "بدي احجز قص شعر بكرة الساعة ١١", NOW)
    assert "أكّد" in replies[0].text
    assert "تم الحجز" in bot.handle(PHONE, "نعم", NOW)[0].text
    assert "تم الحجز" not in bot.handle(PHONE, "1", NOW)[0].text  # language kept, menu again


def test_handoff(bot):
    assert ids(bot.handle(PHONE, now=NOW, payload="human")) == ["menu"]
    assert bot.handle(PHONE, "hello?", NOW) == []
    assert ids(bot.handle(PHONE, now=NOW, payload="menu"))[0] == "book"


def test_customers_do_not_share_state(bot):
    bot.handle("A", "haircut tomorrow at 3pm", NOW)
    assert "Booked" not in bot.handle("B", "yes", NOW)[0].text


def test_reply_language_setting_answers_in_english(store, business):
    from bookingbot.bot import Bot
    business = {**business, "reply_language": "en"}
    replies = Bot(store, business).handle("905550000009", "Merhaba", NOW)
    assert replies[0].buttons[0].title == "Book"
