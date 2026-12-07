"""Bookings, conversation state and free-slot search."""
import json
from datetime import date, datetime, time, timedelta

from .db import Database, IntegrityError

DAY_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


class SlotTaken(Exception):
    pass


class Store:
    def __init__(self, db: Database, business: dict):
        self.db = db
        self.biz = business

    # ---------- conversation state ----------
    def get_state(self, phone: str) -> dict:
        row = self.db.fetchone("SELECT state FROM sessions WHERE phone = ?", (phone,))
        return json.loads(row["state"]) if row else {}

    def save_state(self, phone: str, state: dict, now: datetime) -> None:
        self.db.execute(
            "INSERT INTO sessions (phone, state, updated) VALUES (?, ?, ?) "
            "ON CONFLICT (phone) DO UPDATE SET state = excluded.state, updated = excluded.updated",
            (phone, json.dumps(state, ensure_ascii=False), now.isoformat()),
        )

    def first_time_seen(self, message_id: str) -> bool:
        """Meta can deliver the same webhook twice; only handle each message once."""
        try:
            self.db.execute("INSERT INTO processed_messages (id) VALUES (?)", (message_id,))
            return True
        except IntegrityError:
            return False

    # ---------- bookings ----------
    def create_booking(self, phone, name, service, start: datetime, minutes: int, now: datetime) -> int:
        end = start + timedelta(minutes=minutes)
        if self._overlaps(start, end):
            raise SlotTaken(start.isoformat())
        try:
            return self.db.insert(
                "INSERT INTO bookings (phone, name, service, start_at, end_at, created) "
                "VALUES (?, ?, ?, ?, ?, ?) RETURNING id",
                (phone, name, service, start.isoformat(), end.isoformat(), now.isoformat()),
            )
        except IntegrityError as e:  # someone else booked the same start a moment ago
            raise SlotTaken(start.isoformat()) from e

    def cancel_booking(self, booking_id: int) -> None:
        self.db.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (booking_id,))

    def get_booking(self, booking_id: int):
        return self.db.fetchone("SELECT * FROM bookings WHERE id = ?", (booking_id,))

    def upcoming_for_phone(self, phone: str, now: datetime) -> list:
        return self.db.fetchall(
            "SELECT * FROM bookings WHERE phone = ? AND status = 'booked' AND start_at >= ? ORDER BY start_at",
            (phone, now.isoformat()),
        )

    def all_upcoming(self, now: datetime) -> list:
        return self.db.fetchall(
            "SELECT * FROM bookings WHERE status = 'booked' AND start_at >= ? ORDER BY start_at",
            (now.isoformat(),),
        )

    def due_reminders(self, now: datetime, hours: int = 24) -> list:
        return self.db.fetchall(
            "SELECT * FROM bookings WHERE status = 'booked' AND reminded = 0 AND start_at > ? AND start_at <= ?",
            (now.isoformat(), (now + timedelta(hours=hours)).isoformat()),
        )

    def mark_reminded(self, booking_id: int) -> None:
        self.db.execute("UPDATE bookings SET reminded = 1 WHERE id = ?", (booking_id,))

    def restore_booking(self, booking_id: int) -> None:
        self.db.execute("UPDATE bookings SET status = 'booked' WHERE id = ?", (booking_id,))

    def _overlaps(self, start: datetime, end: datetime, ignore_id: int | None = None) -> bool:
        # ISO strings of the same format sort like datetimes, so text comparison is safe here
        row = self.db.fetchone(
            "SELECT 1 AS hit FROM bookings WHERE status = 'booked' AND start_at < ? AND end_at > ? AND id != ? LIMIT 1",
            (end.isoformat(), start.isoformat(), ignore_id or -1),
        )
        return row is not None

    # ---------- availability ----------
    def opening_hours(self, day: date):
        hours = self.biz["hours"].get(DAY_KEYS[day.weekday()])
        if not hours:
            return None
        opens, closes = (time.fromisoformat(h) for h in hours)
        return datetime.combine(day, opens), datetime.combine(day, closes)

    def free_slots(self, day: date, minutes: int, now: datetime, ignore_id: int | None = None) -> list[datetime]:
        """Free start times on `day` for a service of `minutes` length (business local time).
        `ignore_id` is a booking being moved: its own time does not count as taken."""
        hours = self.opening_hours(day)
        if not hours:
            return []
        step = timedelta(minutes=self.biz.get("slot_minutes", 30))
        length = timedelta(minutes=minutes)
        slots, t = [], hours[0]
        while t + length <= hours[1]:
            if t > now and not self._overlaps(t, t + length, ignore_id):
                slots.append(t)
            t += step
        return slots
