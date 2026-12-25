"""The booking conversation.

Customers mostly tap buttons: Book → service → day → time → Confirm. Every
button carries its own data in its id (for example "day:2026-12-08"), so a tap
is understood exactly, and an old button tapped later is simply re-checked.
Typed messages still work as a shortcut ("haircut tomorrow at 5") and typed
numbers pick the matching button, so the bot also works without buttons.
"""
import re
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta

from .nlu import ARABIC_DIGITS, parse
from .store import SlotTaken, Store
from .texts import day_button, day_label, t

MENU_WORDS = {"menu", "menü", "start", "القائمة", "قائمة"}
PART_START = {"morning": 0, "afternoon": 12, "evening": 17}
MAX_DAYS_SHOWN = 7
MAX_TIMES_SHOWN = 8


@dataclass
class Button:
    id: str
    title: str
    description: str = ""


@dataclass
class Reply:
    text: str
    buttons: list[Button] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


class Bot:
    def __init__(self, store: Store, business: dict):
        self.store = store
        self.biz = business
        self.services = {s["id"]: s for s in business["services"]}

    # ================= entry point =================
    def handle(self, phone: str, text: str | None = None, now: datetime | None = None,
               name: str | None = None, payload: str | None = None) -> list[Reply]:
        """One customer message in (typed `text` or a tapped button `payload`), replies out."""
        now = (now or datetime.now(self.biz["tz"])).replace(tzinfo=None, second=0, microsecond=0)
        st = self.store.get_state(phone) or {}
        if self.biz.get("reply_language"):  # the shop can fix one language for all replies
            st["lang"] = self.biz["reply_language"]
        ctx = _Ctx(phone, name, now, st)

        if text and not payload:
            payload = self._payload_from_text(ctx, text)
        replies = self._dispatch(ctx, payload or "menu") if payload != "" else []

        # remember the buttons we just showed, so a typed "2" can pick the second one
        if replies:
            st["buttons"] = [b.id for b in replies[-1].buttons]
        self.store.save_state(phone, st, now)
        return replies

    # ================= typed messages =================
    def _payload_from_text(self, ctx, text: str) -> str:
        st = ctx.st
        low = text.strip().lower()
        if st.get("mode") == "handoff":
            return "menu" if low in MENU_WORDS else ""  # "" = stay quiet, the shop is answering
        if low in MENU_WORDS:
            return "menu"

        shown = st.get("buttons", [])
        nums = [int(n) for n in re.findall(r"\d+", low.translate(ARABIC_DIGITS))]
        if shown and nums and re.fullmatch(r"[\d\s,+&.and ve و]+", low.translate(ARABIC_DIGITS)):
            if len(nums) == 1 and 1 <= nums[0] <= len(shown):
                return shown[nums[0] - 1]
            package = self._package(shown, nums)
            if package:
                return package

        p = parse(text, self.biz, ctx.now)
        if p["lang"] and not self.biz.get("reply_language"):
            st["lang"] = p["lang"]
        intent = p["intent"]
        confirm = next((b for b in shown if b.startswith("ok:")), None)
        if intent == "yes" and confirm:
            return confirm
        if intent == "no" and confirm:
            return "day:" + confirm[3:13]
        if intent in ("cancel", "reschedule", "list"):
            return "mine"
        if intent == "human":
            return "human"
        if p["service"] or p["date"] or p["time"] or p["part"] or intent == "book":
            return self._shortcut(ctx, p)
        return "menu"

    def _package(self, shown: list[str], nums: list[int]) -> str | None:
        """'1 and 2' on the service list means the package that contains both (see "includes")."""
        if not all(1 <= n <= len(shown) for n in nums):
            return None
        picked = {shown[n - 1].removeprefix("svc:") for n in nums}
        for svc in self.biz["services"]:
            if set(svc.get("includes", [])) == picked:
                return f"svc:{svc['id']}"
        return None

    def _shortcut(self, ctx, p) -> str:
        """Turn a typed request into the furthest screen we can jump to."""
        st = ctx.st
        st["want"] = {k: p[k] for k in ("date", "time", "part") if p.get(k)}
        if p["service"]:
            return f"svc:{p['service']}"
        if st.get("service") and st["want"]:
            return f"svc:{st['service']}"
        return "book"

    # ================= buttons =================
    def _dispatch(self, ctx, payload: str) -> list[Reply]:
        kind, _, arg = payload.partition(":")
        handler = {
            "menu": self._menu, "book": self._services, "svc": self._service_chosen,
            "day": self._times, "later": self._later_times, "time": self._confirm, "ok": self._book,
            "mine": self._my_bookings, "bk": self._booking_actions, "cancel": self._cancel,
            "move": self._move, "human": self._human,
        }.get(kind)
        try:
            return handler(ctx, arg) if handler else self._expired(ctx)
        except (ValueError, KeyError):  # an old or edited button: re-check and start over
            return self._expired(ctx)

    def _menu(self, ctx, _=""):
        lang = ctx.lang
        ctx.st.clear()
        ctx.st["lang"] = lang
        return [Reply(t("menu", lang, biz=self.biz["name"]), [
            Button("book", t("btn_book", lang)),
            Button("mine", t("btn_mine", lang)),
            Button("human", t("btn_human", lang)),
        ])]

    def _expired(self, ctx, _=""):
        return [Reply(t("expired", ctx.lang))] + self._menu(ctx)

    def _human(self, ctx, _=""):
        ctx.st.clear()
        ctx.st.update({"lang": ctx.lang, "mode": "handoff"})
        return [Reply(t("human", ctx.lang), [Button("menu", t("btn_menu", ctx.lang))])]

    # ---------- booking ----------
    def _services(self, ctx, _=""):
        lang = ctx.lang
        ctx.st.pop("reschedule", None)
        return [Reply(t("pick_service", lang), [
            Button(f"svc:{s['id']}", self._name(s["id"], lang),
                   t("service_row", lang, minutes=s["minutes"], price=s["price"]))
            for s in self.biz["services"]
        ])]

    def _service_chosen(self, ctx, service_id: str):
        if service_id not in self.services:
            raise ValueError(service_id)
        ctx.st["service"] = service_id
        want = ctx.st.pop("want", None) or {}
        day = date.fromisoformat(want["date"]) if want.get("date") else None
        if day and self._bookable_day(day, ctx.now):
            if want.get("time"):
                start = datetime.combine(day, datetime.strptime(want["time"], "%H:%M").time())
                if start in self._free(day, ctx):
                    return self._confirm(ctx, start.isoformat())
            if want.get("part"):
                after = datetime.combine(day, datetime.min.time()) + timedelta(hours=PART_START[want["part"]])
                return self._times(ctx, day.isoformat(), after=after - timedelta(minutes=1))
            return self._times(ctx, day.isoformat())
        return self._days(ctx)

    def _days(self, ctx):
        lang, sid = ctx.lang, ctx.st["service"]
        days = []
        d = ctx.now.date()
        last = d + timedelta(days=self.biz.get("booking_days_ahead", 14))
        while d <= last and len(days) < MAX_DAYS_SHOWN:
            if self._free(d, ctx):
                days.append(d)
            d += timedelta(days=1)
        if not days:
            return [Reply(t("no_days", lang, n=self.biz.get("booking_days_ahead", 14)),
                          [Button("human", t("btn_human", lang)), Button("menu", t("btn_menu", lang))])]
        return [Reply(t("pick_day", lang, service=self._name(sid, lang)),
                      [Button(f"day:{d.isoformat()}", day_button(d, ctx.now.date(), lang)) for d in days])]

    def _times(self, ctx, day_iso: str, after: datetime | None = None, note: str | None = None):
        lang = ctx.lang
        if "service" not in ctx.st:
            return self._services(ctx)
        day = date.fromisoformat(day_iso)
        if not self._bookable_day(day, ctx.now):
            raise ValueError(day_iso)
        slots = [s for s in self._free(day, ctx) if after is None or s > after]
        if not slots:
            return [Reply(t("day_full", lang, day=day_label(day, lang)))] + self._days(ctx)
        shown = slots[:MAX_TIMES_SHOWN]
        buttons = [Button(f"time:{s.isoformat()}", f"{s:%H:%M}") for s in shown]
        if len(slots) > len(shown):
            buttons.append(Button(f"later:{shown[-1].isoformat()}", t("btn_later", lang)))
        buttons.append(Button(f"svc:{ctx.st['service']}", t("btn_other_day", lang)))
        text = t("pick_time", lang, service=self._name(ctx.st["service"], lang), day=day_label(day, lang))
        return [Reply(f"{note}\n{text}" if note else text, buttons)]

    def _later_times(self, ctx, last_shown_iso: str):
        last = datetime.fromisoformat(last_shown_iso)
        return self._times(ctx, last.date().isoformat(), after=last)

    def _confirm(self, ctx, start_iso: str):
        lang, sid = ctx.lang, ctx.st["service"]
        start = datetime.fromisoformat(start_iso)
        if start not in self._free(start.date(), ctx):
            return self._times(ctx, start.date().isoformat(), note=t("slot_gone", lang))
        return [Reply(t("confirm", lang, service=self._name(sid, lang), day=day_label(start, lang),
                        time=f"{start:%H:%M}", price=self.services[sid]["price"]), [
            Button(f"ok:{start.isoformat()}", t("btn_confirm", lang)),
            Button(f"day:{start.date().isoformat()}", t("btn_other_time", lang)),
            Button("menu", t("btn_menu", lang)),
        ])]

    def _book(self, ctx, start_iso: str):
        lang, st = ctx.lang, ctx.st
        sid = st["service"]
        start = datetime.fromisoformat(start_iso)
        if not self._bookable_day(start.date(), ctx.now) or start <= ctx.now:
            raise ValueError(start_iso)
        moving = st.get("reschedule")
        if moving:  # free the old time first, so a move to an overlapping time is possible
            self._own_booking(ctx, str(moving))
            self.store.cancel_booking(moving)
        try:
            self.store.create_booking(ctx.phone, ctx.name, sid, start, self.services[sid]["minutes"], ctx.now)
        except SlotTaken:
            if moving:
                self.store.restore_booking(moving)
            return self._times(ctx, start.date().isoformat(), note=t("slot_gone", lang))
        key = "rescheduled" if moving else "booked"
        st.clear()
        st["lang"] = lang
        return [Reply(t(key, lang, service=self._name(sid, lang), day=day_label(start, lang), time=f"{start:%H:%M}"),
                      [Button("mine", t("btn_mine", lang)), Button("menu", t("btn_menu", lang))])]

    # ---------- my bookings ----------
    def _my_bookings(self, ctx, _=""):
        lang = ctx.lang
        rows = self.store.upcoming_for_phone(ctx.phone, ctx.now)
        if not rows:
            return [Reply(t("no_bookings", lang), [Button("book", t("btn_book", lang)),
                                                   Button("menu", t("btn_menu", lang))])]
        buttons = []
        for r in rows[:9]:
            start = datetime.fromisoformat(r["start_at"])
            buttons.append(Button(f"bk:{r['id']}", f"{day_button(start.date(), ctx.now.date(), lang)} {start:%H:%M}",
                                  self._name(r["service"], lang)))
        buttons.append(Button("menu", t("btn_menu", lang)))
        return [Reply(t("my_list", lang), buttons)]

    def _own_booking(self, ctx, booking_id: str):
        row = self.store.get_booking(int(booking_id))
        if not row or row["phone"] != ctx.phone or row["status"] != "booked":
            raise ValueError(booking_id)
        return row

    def _booking_actions(self, ctx, booking_id: str):
        lang = ctx.lang
        row = self._own_booking(ctx, booking_id)
        start = datetime.fromisoformat(row["start_at"])
        return [Reply(t("booking_actions", lang, service=self._name(row["service"], lang),
                        day=day_label(start, lang), time=f"{start:%H:%M}"), [
            Button(f"cancel:{row['id']}", t("btn_cancel", lang)),
            Button(f"move:{row['id']}", t("btn_change", lang)),
            Button("mine", t("btn_back", lang)),
        ])]

    def _cancel(self, ctx, booking_id: str):
        lang = ctx.lang
        row = self._own_booking(ctx, booking_id)
        self.store.cancel_booking(row["id"])
        start = datetime.fromisoformat(row["start_at"])
        return [Reply(t("cancelled", lang, service=self._name(row["service"], lang),
                        day=day_label(start, lang), time=f"{start:%H:%M}"),
                      [Button("book", t("btn_book", lang)), Button("menu", t("btn_menu", lang))])]

    def _move(self, ctx, booking_id: str):
        row = self._own_booking(ctx, booking_id)
        ctx.st.update({"service": row["service"], "reschedule": row["id"]})
        return self._days(ctx)

    # ================= helpers =================
    def _name(self, sid: str, lang: str) -> str:
        names = self.services[sid]["names"]
        return names.get(lang, names["en"])

    def _bookable_day(self, day: date, now: datetime) -> bool:
        limit = now.date() + timedelta(days=self.biz.get("booking_days_ahead", 14))
        return now.date() <= day <= limit and self.store.opening_hours(day) is not None

    def _free(self, day: date, ctx) -> list[datetime]:
        minutes = self.services[ctx.st["service"]]["minutes"]
        return self.store.free_slots(day, minutes, ctx.now, ignore_id=ctx.st.get("reschedule"))

    def reminder_text(self, row) -> str:
        lang = self.store.get_state(row["phone"]).get("lang", "en")
        start = datetime.fromisoformat(row["start_at"])
        return t("reminder", lang, service=self._name(row["service"], lang), biz=self.biz["name"],
                 day=day_label(start, lang), time=f"{start:%H:%M}")


class _Ctx:
    """Everything one message needs: who, when, and their saved conversation state."""

    def __init__(self, phone, name, now, st):
        self.phone, self.name, self.now, self.st = phone, name, now, st

    @property
    def lang(self) -> str:
        return self.st.get("lang") or "en"
