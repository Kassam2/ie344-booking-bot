"""AI agent mode (SE423 – agentic AI).

A Gemini agent that books by itself, using tools instead of buttons. It follows a ReAct-style loop:

    customer message -> model thinks -> calls a tool -> sees the result -> ... -> replies

Parts of the agent:
  * Perception   – the customer's typed message, in English, Turkish or Arabic
  * Memory       – the conversation (including tool calls and results) saved per chat in the database
  * Tools        – list_services, find_free_times, book_appointment, my_bookings, cancel_booking,
                   handoff_to_human. They call the same Store as the button bot, so both see the same bookings.
  * Guardrails   – checked in code, not left to the model: real free times only, booking window,
                   own bookings only, and no booking or cancelling unless the customer's last message is a "yes".
  * Step limit   – at most MAX_STEPS model calls per message, so the loop always ends.

Every step is returned as a trace, so the web page can show how the agent reached its answer.
"""
import re
from collections.abc import Callable
from datetime import date, datetime, timedelta

from . import llm, nlu
from .store import SlotTaken, Store

MAX_STEPS = 6
MAX_HISTORY = 30

SYSTEM = """You are the booking assistant of "{name}", a barber shop in Istanbul, chatting on WhatsApp.
Now: {now} ({weekday}). Opening hours: {hours}. Bookings are possible up to {days} days ahead.
Services (id: name, minutes, price): {services}. You know these already; do not call list_services for them.

How you work:
- Always reply in English, even if the customer writes in another language. Keep replies short and friendly, 1-3 sentences.
- Use your tools for free times and bookings. Never invent services, prices or free times.
- Write dates in a friendly way ("tomorrow, Saturday 26 Dec"). Offer times as a short list.
- To book: find out the service and the day, call find_free_times, offer at most 4 times,
  then repeat the choice (service, day, time, price) and ask the customer to confirm.
  Only after the customer clearly says yes, call book_appointment with customer_confirmed=true.
- To cancel: call my_bookings, make sure which booking, ask for a yes, then call cancel_booking.
- To change a booking: book the new time first (with a yes), then cancel the old one.
- If the customer is angry, has a complaint, or asks for a person, call handoff_to_human.
- Ask one question at a time. Times are 24h (HH:MM). Dates for tools are YYYY-MM-DD."""

TOOLS = [
    {"name": "list_services", "description": "List the shop's services with id, name, minutes and price in TRY.",
     "parameters": {"type": "object", "properties": {}}},
    {"name": "find_free_times", "description": "Free start times for a service on one day.",
     "parameters": {"type": "object", "properties": {
         "service": {"type": "string", "description": "service id from list_services"},
         "date": {"type": "string", "description": "YYYY-MM-DD"}}, "required": ["service", "date"]}},
    {"name": "book_appointment", "description": "Book a time. Only after the customer said yes to the exact choice.",
     "parameters": {"type": "object", "properties": {
         "service": {"type": "string"},
         "start": {"type": "string", "description": "YYYY-MM-DDTHH:MM"},
         "customer_confirmed": {"type": "boolean"}}, "required": ["service", "start", "customer_confirmed"]}},
    {"name": "my_bookings", "description": "This customer's upcoming bookings.",
     "parameters": {"type": "object", "properties": {}}},
    {"name": "cancel_booking", "description": "Cancel one of this customer's bookings. Only after the customer said yes.",
     "parameters": {"type": "object", "properties": {
         "booking_id": {"type": "integer"}, "customer_confirmed": {"type": "boolean"}},
         "required": ["booking_id", "customer_confirmed"]}},
    {"name": "handoff_to_human", "description": "Pass the chat to the shop owner.",
     "parameters": {"type": "object", "properties": {"reason": {"type": "string"}}, "required": ["reason"]}},
]

YES_EXTRA = {"yes please", "go ahead", "book it", "do it", "correct", "perfect", "evet lütfen", "tamamdır", "تمام", "اكيد", "أكيد", "ماشي"}


def said_yes(text: str) -> bool:
    """Guardrail: did the customer clearly agree in their last message?"""
    low = re.sub(r"[^\w\s]", " ", text.lower()).strip()
    words = set(low.split())
    if words & nlu.YES and not words & nlu.NO:
        return True
    return any(p in text.lower() for p in YES_EXTRA)


class BookingAgent:
    def __init__(self, store: Store, business: dict, generate: Callable = llm.generate):
        self.store, self.biz, self.generate = store, business, generate
        self.services = {s["id"]: s for s in business["services"]}

    # ---------- the loop ----------
    def run(self, chat_id: str, text: str, now: datetime) -> dict:
        state = self.store.get_state(chat_id) or {}
        history = state.get("history", [])
        history.append({"role": "user", "parts": [{"text": text}]})
        trace, reply = [], None
        ctx = {"chat_id": chat_id, "now": now, "text": text}
        for step in range(1, MAX_STEPS + 1):
            try:
                content, seconds = self.generate(history, system=self._system(now), tools=TOOLS, temperature=0.2)
            except llm.LLMError as e:
                trace.append({"step": step, "type": "error", "detail": str(e)[:200]})
                reply = "Sorry, I can't think right now. Please try again in a minute, or use the button bot."
                break
            content["role"] = "model"
            history.append(content)
            calls = [p["functionCall"] for p in content["parts"] if "functionCall" in p]
            thought = llm.text_of(content).strip()
            if not calls:
                reply = thought or "…"
                trace.append({"step": step, "type": "reply", "text": reply, "seconds": round(seconds, 2)})
                break
            results = []
            for call in calls:
                args = call.get("args") or {}
                result = self._run_tool(call["name"], args, ctx)
                trace.append({"step": step, "type": "tool", "name": call["name"], "args": args,
                              "result": result, "seconds": round(seconds, 2)})
                results.append({"functionResponse": {"name": call["name"], "response": {"result": result}}})
            history.append({"role": "user", "parts": results})
        else:
            reply = "Sorry, that took too many steps. Could you say it more simply?"
            trace.append({"step": MAX_STEPS, "type": "stopped", "detail": "step limit reached"})
        if ctx.get("handoff"):
            state["handoff"] = ctx["handoff"]  # the owner sees this chat needs a person
        state["history"] = self._trim(history)
        self.store.save_state(chat_id, state, now)
        return {"reply": reply, "trace": trace}

    def _system(self, now: datetime) -> str:
        hours = ", ".join(f"{d} {h[0]}-{h[1]}" if h else f"{d} closed" for d, h in self.biz["hours"].items())
        return SYSTEM.format(name=self.biz["name"], now=now.strftime("%Y-%m-%d %H:%M"), weekday=now.strftime("%A"),
                             hours=hours, days=self.biz.get("booking_days_ahead", 14),
                             services="; ".join(f'{s["id"]}: {s["names"]["en"]}, {s["minutes"]} min, {s["price"]} TRY'
                                                for s in self.biz["services"]))

    @staticmethod
    def _trim(history: list) -> list:
        """Keep the last turns, cutting only at a typed customer message so tool calls stay paired."""
        if len(history) <= MAX_HISTORY:
            return history
        for i in range(len(history) - MAX_HISTORY, len(history)):
            if history[i]["role"] == "user" and "text" in history[i]["parts"][0]:
                return history[i:]
        return history[-1:]

    # ---------- tools ----------
    def _run_tool(self, name: str, args: dict, ctx: dict):
        tool = getattr(self, f"_tool_{name}", None)
        if not tool:
            return {"error": f"unknown tool {name}"}
        try:
            return tool(ctx, **args)
        except TypeError as e:
            return {"error": f"bad arguments: {e}"}
        except ValueError as e:
            return {"error": str(e)}

    def _tool_list_services(self, ctx):
        return [{"id": s["id"], "name": s["names"]["en"], "minutes": s["minutes"], "price_try": s["price"]}
                for s in self.biz["services"]]

    def _service(self, service: str) -> dict:
        if service not in self.services:
            raise ValueError(f"unknown service '{service}'. Use an id from list_services.")
        return self.services[service]

    def _check_day(self, day: date, now: datetime):
        limit = now.date() + timedelta(days=self.biz.get("booking_days_ahead", 14))
        if not now.date() <= day <= limit:
            raise ValueError(f"{day} is outside the booking window ({now.date()} to {limit}).")
        if self.store.opening_hours(day) is None:
            raise ValueError(f"The shop is closed on {day:%A} {day}.")

    def _tool_find_free_times(self, ctx, service: str, date: str):
        svc = self._service(service)
        day = datetime.strptime(date, "%Y-%m-%d").date()
        self._check_day(day, ctx["now"])
        slots = self.store.free_slots(day, svc["minutes"], ctx["now"])
        return {"date": date, "weekday": day.strftime("%A"), "free": [f"{s:%H:%M}" for s in slots]}

    def _tool_book_appointment(self, ctx, service: str, start: str, customer_confirmed: bool):
        svc = self._service(service)
        if not customer_confirmed or not said_yes(ctx["text"]):
            return {"error": "Not booked: the customer has not said yes yet. Ask them to confirm first."}
        when = datetime.fromisoformat(start)
        self._check_day(when.date(), ctx["now"])
        if when not in self.store.free_slots(when.date(), svc["minutes"], ctx["now"]):
            return {"error": f"{start} is not free. Call find_free_times again."}
        try:
            booking_id = self.store.create_booking(ctx["chat_id"], None, service, when, svc["minutes"], ctx["now"])
        except SlotTaken:
            return {"error": f"{start} was just taken by someone else."}
        return {"booked": True, "booking_id": booking_id, "service": svc["names"]["en"],
                "start": start, "price_try": svc["price"]}

    def _tool_my_bookings(self, ctx):
        rows = self.store.upcoming_for_phone(ctx["chat_id"], ctx["now"])
        return [{"booking_id": r["id"], "service": self.services[r["service"]]["names"]["en"],
                 "start": r["start_at"][:16]} for r in rows]

    def _tool_cancel_booking(self, ctx, booking_id: int, customer_confirmed: bool):
        row = self.store.get_booking(int(booking_id))
        if not row or row["phone"] != ctx["chat_id"] or row["status"] != "booked":
            return {"error": "No such booking for this customer. Call my_bookings."}
        if not customer_confirmed or not said_yes(ctx["text"]):
            return {"error": "Not cancelled: the customer has not said yes yet. Ask them to confirm first."}
        self.store.cancel_booking(row["id"])
        return {"cancelled": True, "booking_id": row["id"]}

    def _tool_handoff_to_human(self, ctx, reason: str):
        ctx["handoff"] = reason
        return {"handed_off": True, "note": "Tell the customer the shop will reply here soon."}

