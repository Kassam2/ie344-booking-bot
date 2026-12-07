"""The booking conversation. One call to Bot.handle() = one customer message in, replies out."""
import re
from datetime import date, datetime, timedelta

from .nlu import ARABIC_DIGITS, parse
from .store import SlotTaken, Store
from .texts import day_label, t

MENU_WORDS = {"menu", "menü", "bot", "start", "القائمة", "قائمة"}
PART_RANGES = {"morning": (0, 12), "afternoon": (12, 17), "evening": (17, 24)}


class Bot:
    def __init__(self, store: Store, business: dict):
        self.store = store
        self.biz = business
        self.services = {s["id"]: s for s in business["services"]}

    # ---------- helpers ----------
    def _svc_name(self, sid, lang):
        return self.services[sid]["names"].get(lang, self.services[sid]["names"]["en"])

    def _services_list(self, lang):
        cur = {"en": "TL", "tr": "TL", "ar": "ليرة"}[lang]
        mins = {"en": "min", "tr": "dk", "ar": "د"}[lang]
        return "\n".join(f"{i}) {self._svc_name(s['id'], lang)} ({s['minutes']} {mins}, {s['price']} {cur})"
                         for i, s in enumerate(self.biz["services"], 1))

    def _slot_list(self, slots, lang):
        return "\n".join(f"{i}) {day_label(s, lang)} {s:%H:%M}" for i, s in enumerate(slots, 1))

    def _booking_list(self, rows, lang):
        return "\n".join(
            f"{i}) {self._svc_name(r['service'], lang)} – {day_label(datetime.fromisoformat(r['start_at']), lang)} "
            f"{datetime.fromisoformat(r['start_at']):%H:%M}" for i, r in enumerate(rows, 1))

    @staticmethod
    def _reset(st: dict, mode: str = "idle", **extra) -> None:
        """Forget the current conversation step but keep the customer's language."""
        lang = st.get("lang", "en")
        st.clear()
        st.update({"mode": mode, "lang": lang, **extra})

    def _welcome(self, st):
        """Greet and list the services; a number reply then picks a service."""
        lang = st["lang"]
        self._reset(st, "ask_service")
        return [t("welcome", lang, biz=self.biz["name"], services=self._services_list(lang))]

    # ---------- main entry ----------
    def handle(self, phone: str, text: str, now: datetime | None = None, name: str | None = None) -> list[str]:
        now = (now or datetime.now(self.biz["tz"])).replace(tzinfo=None, second=0, microsecond=0)
        st = self.store.get_state(phone) or {"mode": "idle"}
        p = parse(text, self.biz, now)
        # Follow the customer's language, but a bare "ok" or "2" should not switch it.
        if p["lang"] and (p["intent"] not in ("choice", "yes", "no") or "lang" not in st):
            st["lang"] = p["lang"]
        st.setdefault("lang", "en")
        replies = self._route(phone, name, st, p, text, now)
        self.store.save_state(phone, st, now)
        return replies

    def _route(self, phone, name, st, p, text, now):
        lang, mode, intent = st["lang"], st.get("mode", "idle"), p["intent"]

        if mode == "handoff":
            if text.strip().lower() in MENU_WORDS:
                return self._welcome(st)
            return []  # the owner is answering this chat

        if intent == "human":
            self._reset(st, "handoff")
            return [t("human", lang)]
        if intent == "cancel":
            return self._start_pick(phone, st, now, "cancel")
        if intent == "reschedule" and mode not in ("pick_slot", "confirm_slot"):
            return self._start_pick(phone, st, now, "change")
        if intent == "list":
            rows = self.store.upcoming_for_phone(phone, now)
            self._reset(st)
            return [t("your_bookings", lang, options=self._booking_list(rows, lang)) if rows else t("no_bookings", lang)]

        has_info = any(p.get(k) for k in ("service", "date", "time", "part"))

        if intent == "greet" and not has_info:
            return self._welcome(st)

        if mode == "pick_slot":
            if intent == "choice":
                opts = st.get("options", [])
                if 1 <= p["choice"] <= len(opts):
                    return self._book(phone, name, st, datetime.fromisoformat(opts[p["choice"] - 1]), now)
                return [t("pick_number", lang)]
            if not has_info:
                return [t("pick_number", lang)]
        if mode == "confirm_slot":
            if intent == "yes" or (intent == "choice" and p["choice"] == 1):
                return self._book(phone, name, st, datetime.fromisoformat(st["options"][0]), now)
            if intent == "no" and not has_info:
                st["time"] = None
                return self._offer(st, now)
        if mode in ("pick_cancel", "pick_change") and intent == "choice":
            ids = st.get("targets", [])
            if not 1 <= p["choice"] <= len(ids):
                return [t("pick_number", lang)]
            return self._picked(st, ids[p["choice"] - 1])
        if mode == "confirm_cancel":
            if intent == "yes":
                self.store.cancel_booking(st["target"])
                self._reset(st)
                return [t("cancelled", lang)]
            if intent == "no":
                self._reset(st)
                return [t("kept", lang)]
        if mode == "ask_service" and not p.get("service"):
            picked = self._services_from_numbers(text)
            if picked:
                p["service"], has_info = picked, True
            elif not has_info:
                return [t("service_hint", lang, services=self._services_list(lang))]

        if intent == "book" or has_info or mode in ("ask_service", "ask_date", "pick_slot", "confirm_slot"):
            for k in ("service", "date", "time", "part"):
                if p.get(k):
                    st[k] = p[k]
            if p.get("date") and not p.get("time"):
                st["time"] = None  # a new day resets an old exact time
            return self._next_booking_step(st, now)

        return self._welcome(st)

    def _services_from_numbers(self, text: str) -> str | None:
        """Read "2", "1 and 2" or "1,2" as a service. Two numbers that make up a
        package (see "includes" in business.json) select that package."""
        svcs = self.biz["services"]
        nums = {int(n) for n in re.findall(r"\d+", text.translate(ARABIC_DIGITS))}
        if not nums or not all(1 <= n <= len(svcs) for n in nums):
            return None
        ids = {svcs[n - 1]["id"] for n in nums}
        if len(ids) == 1:
            return ids.pop()
        for svc in svcs:
            if set(svc.get("includes", [])) == ids:
                return svc["id"]
        return None

    # ---------- booking ----------
    def _next_booking_step(self, st, now):
        lang = st["lang"]
        if not st.get("service"):
            if len(self.services) == 1:
                st["service"] = next(iter(self.services))
            else:
                st["mode"] = "ask_service"
                return [t("ask_service", lang, services=self._services_list(lang))]
        if not st.get("date"):
            st["mode"] = "ask_date"
            return [t("ask_date", lang)]
        day = date.fromisoformat(st["date"])
        if day < now.date():
            st["date"] = None
            st["mode"] = "ask_date"
            return [t("ask_date", lang)]
        limit = self.biz.get("booking_days_ahead", 14)
        if day > now.date() + timedelta(days=limit):
            st["date"], st["mode"] = None, "ask_date"
            return [t("too_far", lang, n=limit)]
        if not self.store.opening_hours(day):
            st["date"], st["mode"] = None, "ask_date"
            return [t("closed", lang, day=day_label(day, lang).split()[0])]
        return self._offer(st, now)

    def _offer(self, st, now):
        lang, sid = st["lang"], st["service"]
        minutes = self.services[sid]["minutes"]
        day = date.fromisoformat(st["date"])
        slots = self.store.free_slots(day, minutes, now)
        svc = self._svc_name(sid, lang)

        if st.get("time"):
            want = datetime.combine(day, datetime.strptime(st["time"], "%H:%M").time())
            if want in slots:
                st["mode"], st["options"] = "confirm_slot", [want.isoformat()]
                return [t("offer_exact", lang, time=st["time"], day=day_label(day, lang), service=svc)]
            slots = sorted(slots, key=lambda s: abs((s - want).total_seconds()))[:3]
            slots.sort()
        elif st.get("part"):
            lo, hi = PART_RANGES[st["part"]]
            in_part = [s for s in slots if lo <= s.hour < hi]
            slots = in_part or slots

        if slots:
            slots = slots[:3]
            st["mode"], st["options"] = "pick_slot", [s.isoformat() for s in slots]
            return [t("offer", lang, service=svc, day=day_label(day, lang), options=self._slot_list(slots, lang))]

        # the day is full: look at the next days
        found, d = [], day
        for _ in range(self.biz.get("booking_days_ahead", 14)):
            d += timedelta(days=1)
            found += self.store.free_slots(d, minutes, now)[: 3 - len(found)]
            if len(found) >= 3:
                break
        if not found:
            self._reset(st)
            return [t("nothing_free", lang)]
        st["mode"], st["options"] = "pick_slot", [s.isoformat() for s in found]
        return [t("no_slots", lang, day=day_label(day, lang), options=self._slot_list(found, lang))]

    def _book(self, phone, name, st, start, now):
        lang, sid = st["lang"], st["service"]
        try:
            self.store.create_booking(phone, name, sid, start, self.services[sid]["minutes"], now)
        except SlotTaken:
            st["time"] = None
            st["date"] = start.date().isoformat()
            replies = self._offer(st, now)
            opts = [datetime.fromisoformat(o) for o in st.get("options", [])]
            return [t("slot_gone", lang, options=self._slot_list(opts, lang))] if opts else replies
        key = "booked"
        if st.get("reschedule"):
            self.store.cancel_booking(st["reschedule"])
            key = "rescheduled"
        self._reset(st)
        return [t(key, lang, service=self._svc_name(sid, lang), day=day_label(start, lang), time=f"{start:%H:%M}")]

    # ---------- cancel / change ----------
    def _start_pick(self, phone, st, now, kind):
        lang = st["lang"]
        rows = self.store.upcoming_for_phone(phone, now)
        self._reset(st)
        if not rows:
            return [t("no_bookings", lang)]
        st["kind"] = kind
        if len(rows) == 1:
            return self._picked(st, rows[0]["id"])
        st["mode"] = "pick_cancel" if kind == "cancel" else "pick_change"
        st["targets"] = [r["id"] for r in rows]
        return [t("which_cancel" if kind == "cancel" else "which_change", lang,
                  options=self._booking_list(rows, lang))]

    def _picked(self, st, booking_id):
        lang, kind = st["lang"], st.get("kind", "cancel")
        row = self.store.get_booking(booking_id)
        start = datetime.fromisoformat(row["start_at"])
        if kind == "cancel":
            st.update({"mode": "confirm_cancel", "target": booking_id})
            return [t("confirm_cancel", lang, service=self._svc_name(row["service"], lang),
                      day=day_label(start, lang), time=f"{start:%H:%M}")]
        self._reset(st, "ask_date", service=row["service"], reschedule=booking_id)
        return [t("change_when", lang)]

    # ---------- reminders ----------
    def reminder_text(self, row) -> str:
        st = self.store.get_state(row["phone"])
        lang = st.get("lang", "en")
        start = datetime.fromisoformat(row["start_at"])
        return t("reminder", lang, service=self._svc_name(row["service"], lang), biz=self.biz["name"],
                 day=day_label(start, lang), time=f"{start:%H:%M}")
