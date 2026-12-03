from datetime import date, datetime

import pytest

from bookingbot.store import SlotTaken

NOW = datetime(2026, 12, 2, 10, 0)


def test_free_slots_follow_opening_hours(store):
    slots = store.free_slots(date(2026, 12, 3), 30, NOW)  # Thursday 09:00-19:00
    assert slots[0] == datetime(2026, 12, 3, 9, 0)
    assert slots[-1] == datetime(2026, 12, 3, 18, 30)
    assert len(slots) == 20


def test_no_slots_in_the_past_or_on_closed_days(store):
    assert all(s > NOW for s in store.free_slots(date(2026, 12, 2), 30, NOW))
    assert store.free_slots(date(2026, 12, 6), 30, NOW) == []  # Sunday


def test_booking_blocks_overlapping_slots(store):
    store.create_booking("1", None, "combo", datetime(2026, 12, 3, 10, 0), 60, NOW)
    slots = store.free_slots(date(2026, 12, 3), 30, NOW)
    assert datetime(2026, 12, 3, 10, 0) not in slots
    assert datetime(2026, 12, 3, 10, 30) not in slots
    assert datetime(2026, 12, 3, 11, 0) in slots


def test_double_booking_is_refused(store):
    store.create_booking("1", None, "haircut", datetime(2026, 12, 3, 10, 0), 30, NOW)
    with pytest.raises(SlotTaken):
        store.create_booking("2", None, "haircut", datetime(2026, 12, 3, 10, 0), 30, NOW)


def test_cancel_frees_the_slot(store):
    bid = store.create_booking("1", None, "haircut", datetime(2026, 12, 3, 10, 0), 30, NOW)
    store.cancel_booking(bid)
    assert datetime(2026, 12, 3, 10, 0) in store.free_slots(date(2026, 12, 3), 30, NOW)


def test_due_reminders(store):
    soon = store.create_booking("1", None, "haircut", datetime(2026, 12, 3, 9, 0), 30, NOW)
    store.create_booking("1", None, "haircut", datetime(2026, 12, 9, 9, 0), 30, NOW)
    assert [r["id"] for r in store.due_reminders(NOW, hours=24)] == [soon]
    store.mark_reminded(soon)
    assert store.due_reminders(NOW, hours=24) == []
