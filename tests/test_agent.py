"""The agent loop and its guardrails, with a scripted fake model instead of Gemini."""
from bookingbot.agent import BookingAgent, said_yes

from .conftest import NOW


def scripted(*turns):
    """A fake model: each turn is either a reply string or a (tool name, args) call."""
    queue = list(turns)

    def generate(history, **kwargs):
        turn = queue.pop(0)
        if isinstance(turn, str):
            return {"parts": [{"text": turn}]}, 0.1
        name, args = turn
        return {"parts": [{"functionCall": {"name": name, "args": args}}]}, 0.1
    return generate


def test_finds_free_times_then_replies(store, business):
    agent = BookingAgent(store, business, scripted(("find_free_times", {"service": "haircut", "date": "2026-12-03"}),
                                                   "I have 09:00 or 09:30. Which one?"))
    out = agent.run("agent-t1", "haircut tomorrow", NOW)
    assert out["reply"].startswith("I have")
    tool = out["trace"][0]
    assert tool["name"] == "find_free_times" and "09:00" in tool["result"]["free"]


def test_will_not_book_without_a_yes(store, business):
    agent = BookingAgent(store, business, scripted(
        ("book_appointment", {"service": "haircut", "start": "2026-12-03T09:00", "customer_confirmed": True}),
        "Shall I book 09:00?"))
    out = agent.run("agent-t2", "haircut tomorrow 9", NOW)
    assert "error" in out["trace"][0]["result"]
    assert store.upcoming_for_phone("agent-t2", NOW) == []


def test_books_after_yes_and_remembers_the_chat(store, business):
    agent = BookingAgent(store, business, scripted(
        "Haircut tomorrow at 09:00 for 400 TRY. Shall I book it?",
        ("book_appointment", {"service": "haircut", "start": "2026-12-03T09:00", "customer_confirmed": True}),
        "Done! See you tomorrow at 09:00."))
    agent.run("agent-t3", "haircut tomorrow 9", NOW)
    out = agent.run("agent-t3", "yes please", NOW)
    assert out["trace"][0]["result"]["booked"] is True
    assert len(store.upcoming_for_phone("agent-t3", NOW)) == 1
    assert len(store.get_state("agent-t3")["history"]) == 6  # text, reply, text, tool call, tool result, reply


def test_rejects_closed_day_and_unknown_service(store, business):
    agent = BookingAgent(store, business, scripted(
        ("find_free_times", {"service": "nails", "date": "2026-12-03"}),
        ("find_free_times", {"service": "haircut", "date": "2027-03-01"}),
        "Sorry."))
    out = agent.run("agent-t4", "nails in march", NOW)
    assert "unknown service" in out["trace"][0]["result"]["error"]
    assert "outside the booking window" in out["trace"][1]["result"]["error"]


def test_cannot_cancel_someone_elses_booking(store, business):
    other = store.create_booking("agent-other", None, "haircut", NOW.replace(day=3, hour=9), 30, NOW)
    agent = BookingAgent(store, business, scripted(
        ("cancel_booking", {"booking_id": other, "customer_confirmed": True}), "I can't find that booking."))
    out = agent.run("agent-t5", "yes cancel it", NOW)
    assert "No such booking" in out["trace"][0]["result"]["error"]


def test_step_limit_stops_a_loop(store, business):
    call = ("list_services", {})
    agent = BookingAgent(store, business, scripted(*[call] * 10))
    out = agent.run("agent-t6", "hi", NOW)
    assert out["trace"][-1]["type"] == "stopped"


def test_said_yes():
    assert said_yes("yes") and said_yes("Evet") and said_yes("نعم") and said_yes("yes please book it")
    assert not said_yes("no") and not said_yes("maybe later") and not said_yes("what times are free?")
