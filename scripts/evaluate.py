"""Run scripted customer conversations against the bot and report how many succeed.

Usage:  python -m scripts.evaluate            (rule-based parser)
        GEMINI_API_KEY=... python -m scripts.evaluate   (with the LLM)

The simulated customer only types (no button taps), which is the harder case:
taps are exact by design. Each scenario is a list of customer messages and the booking we expect to exist
afterwards (service + start time), or None when we expect no active booking.
Time is frozen at Wednesday 2 Dec 2026 10:00 so results are repeatable.
"""
import tempfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from bookingbot.bot import Bot
from bookingbot.config import load_business
from bookingbot.db import Database
from bookingbot.store import Store

NOW = datetime(2026, 12, 2, 10, 0)

# (category, language, messages, expected (service, start) or None)
# The customer only TYPES here (no taps): typed numbers pick the buttons the bot showed.
# "<first>" stands for a customer who keeps picking the first option until booked.
SCENARIOS = [
    ("typed: all details in one message", "en", ["I want a haircut tomorrow at 3pm", "yes"], ("haircut", "2026-12-03T15:00")),
    ("typed: all details in one message", "en", ["Book a beard trim on Friday at 11:00", "yes"], ("beard", "2026-12-04T11:00")),
    ("typed: all details in one message", "tr", ["Yarın saat 11'de saç kesimi randevusu", "evet"], ("haircut", "2026-12-03T11:00")),
    ("typed: all details in one message", "tr", ["Cuma 14:30 saç ve sakal", "evet"], ("combo", "2026-12-04T14:30")),
    ("typed: all details in one message", "ar", ["بدي احجز قص شعر بكرة الساعة ١١", "نعم"], ("haircut", "2026-12-03T11:00")),
    ("typed: all details in one message", "ar", ["احجز لي تهذيب اللحية يوم السبت الساعة 12", "نعم"], ("beard", "2026-12-05T12:00")),
    ("typed: numbers for each step", "en", ["hi", "1", "1", "2", "1", "yes"], ("haircut", "2026-12-03T09:00")),
    ("typed: numbers for each step", "en", ["I need an appointment", "beard", "saturday afternoon", "2", "yes"], ("beard", "2026-12-05T12:30")),
    ("typed: numbers for each step", "tr", ["Merhaba", "1", "2", "yarın akşam", "1", "evet"], ("beard", "2026-12-03T17:00")),
    ("typed: numbers for each step", "tr", ["Randevu almak istiyorum", "saç kesimi", "cuma sabah", "3", "evet"], ("haircut", "2026-12-04T10:00")),
    ("typed: numbers for each step", "ar", ["مرحبا", "1", "3", "2", "1", "نعم"], ("combo", "2026-12-03T09:00")),
    ("typed: numbers for each step", "ar", ["بدي موعد", "قص شعر", "السبت الصبح", "1", "نعم"], ("haircut", "2026-12-05T10:00")),
    ("typed: date as number", "en", ["haircut on 7/12 at 10:00", "yes"], ("haircut", "2026-12-07T10:00")),
    ("typed: date as number", "tr", ["8.12.2026 saat 16:00 sakal", "evet"], ("beard", "2026-12-08T16:00")),
    ("typed: closed day, then another", "en", ["haircut on sunday", "monday at 9am", "yes"], ("haircut", "2026-12-07T09:00")),
    ("typed: closed day, then another", "tr", ["pazar günü saç kesimi", "pazartesi saat 10", "evet"], ("haircut", "2026-12-07T10:00")),
    ("typed: says no, picks other time", "en", ["haircut tomorrow at 3pm", "no", "2", "yes"], ("haircut", "2026-12-03T09:30")),
    ("typed: vague time", "en", ["can I get a haircut tomorrow after work", "1", "yes"], ("haircut", "2026-12-03T17:00")),
    ("typed: vague time", "en", ["haircut sometime next week", "monday", "1", "yes"], ("haircut", "2026-12-07T09:00")),
    ("typed: vague time", "en", ["need a trim for my beard asap", "today", "1", "yes"], ("beard", "2026-12-02T10:30")),
    ("typed: cancel", "en", ["haircut tomorrow at 3pm", "yes", "cancel please", "1", "1"], None),
    ("typed: cancel", "tr", ["yarın saat 3'te saç kesimi", "evet", "randevumu iptal etmek istiyorum", "1", "1"], None),
    ("typed: cancel", "ar", ["قص شعر بكرة الساعة ٣", "نعم", "بدي الغي الحجز", "1", "1"], None),
    ("typed: change time", "en", ["haircut tomorrow at 3pm", "yes", "can I change my appointment", "1", "2", "friday at 10:00", "yes"], ("haircut", "2026-12-04T10:00")),
    ("typed: change time", "tr", ["yarın 15:00 saç kesimi", "evet", "randevumu değiştirmek istiyorum", "1", "2", "cuma saat 10", "evet"], ("haircut", "2026-12-04T10:00")),
    ("typed: change time", "ar", ["قص شعر بكرة الساعة ٣", "نعم", "بدي غير الموعد", "1", "2", "الجمعة الساعة ١٠", "نعم"], ("haircut", "2026-12-04T10:00")),
    # Harder, informal messages: typos, slang, no keywords.
    ("typed: informal / typos", "en", ["can u fit me in tmrw for a hair cut around 4", "<first>"], ("haircut", "2026-12-03T16:00")),
    ("typed: informal / typos", "en", ["need a haricut fri", "<first>"], ("haircut", "2026-12-04T09:00")),
    ("typed: informal / typos", "en", ["my beard is a mess, any time on saturday?", "<first>"], ("beard", "2026-12-05T10:00")),
    ("typed: informal / typos", "en", ["hair + beard thursday 5:30pm", "<first>"], ("combo", "2026-12-03T17:30")),
    ("typed: informal / typos", "tr", ["yarin 5 gibi sac kestirmek istiyorum", "<first>"], ("haircut", "2026-12-03T17:00")),
    ("typed: informal / typos", "tr", ["cumartesi öğleden sonra sakal için müsait misiniz", "<first>"], ("beard", "2026-12-05T12:00")),
    ("typed: informal / typos", "ar", ["ممكن موعد حلاقة شعر بكرا العصر", "<first>"], ("haircut", "2026-12-03T12:00")),
    ("typed: informal / typos", "ar", ["بدي ظبط دقني الجمعة", "<first>"], ("beard", "2026-12-04T09:00")),
]


def run_scenario(messages):
    with tempfile.TemporaryDirectory() as tmp:
        business = load_business()
        store = Store(Database(f"sqlite:///{Path(tmp) / 'eval.db'}"), business)
        bot = Bot(store, business)
        transcript = []
        def say(text):
            transcript.append(("customer", text))
            replies = bot.handle("eval", text, NOW)
            for reply in replies:
                transcript.append(("bot", reply.text + "".join(f" [{b.title}]" for b in reply.buttons)))
            return replies

        for text in messages:
            if text != "<first>":
                say(text)
                continue
            for _ in range(4):  # keep taking the first option until a booking exists
                if store.upcoming_for_phone("eval", NOW):
                    break
                say("1")
        rows = store.upcoming_for_phone("eval", NOW)
        result = [(r["service"], r["start_at"][:16]) for r in rows]
        return result, transcript


def main(verbose: bool = False):
    by_cat = defaultdict(lambda: [0, 0])
    by_lang = defaultdict(lambda: [0, 0])
    failures = []
    for cat, lang, messages, expected in SCENARIOS:
        result, transcript = run_scenario(messages)
        ok = result == ([expected] if expected else [])
        for bucket in (by_cat[cat], by_lang[lang]):
            bucket[0] += ok
            bucket[1] += 1
        if not ok:
            failures.append((cat, lang, expected, result, transcript))

    total = sum(v[0] for v in by_cat.values()), sum(v[1] for v in by_cat.values())
    print(f"{'Scenario type':<34} {'Passed':>8}")
    for cat, (ok, n) in by_cat.items():
        print(f"{cat:<34} {ok:>3} / {n}")
    print(f"{'By language':<34}")
    for lang, (ok, n) in by_lang.items():
        print(f"  {lang:<32} {ok:>3} / {n}")
    print(f"{'TOTAL':<34} {total[0]:>3} / {total[1]}  ({100 * total[0] / total[1]:.0f}%)")

    for cat, lang, expected, result, transcript in failures:
        print(f"\nFAILED [{lang}] {cat}: expected {expected}, got {result}")
        if verbose:
            for who, text in transcript:
                print(f"   {who:>8}: {text}")


if __name__ == "__main__":
    import sys
    main(verbose="-v" in sys.argv)
