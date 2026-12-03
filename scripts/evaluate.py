"""Run scripted customer conversations against the bot and report how many succeed.

Usage:  python -m scripts.evaluate            (rule-based parser)
        GEMINI_API_KEY=... python -m scripts.evaluate   (with the LLM)

Each scenario is a list of customer messages and the booking we expect to exist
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
SCENARIOS = [
    ("book: all details in one message", "en", ["I want a haircut tomorrow at 3pm", "yes"], ("haircut", "2026-12-03T15:00")),
    ("book: all details in one message", "en", ["Book a beard trim on Friday at 11:00", "yes"], ("beard", "2026-12-04T11:00")),
    ("book: all details in one message", "tr", ["Yarın saat 11'de saç kesimi randevusu", "evet"], ("haircut", "2026-12-03T11:00")),
    ("book: all details in one message", "tr", ["Cuma 14:30 saç ve sakal", "evet"], ("combo", "2026-12-04T14:30")),
    ("book: all details in one message", "ar", ["بدي احجز قص شعر بكرة الساعة ١١", "نعم"], ("haircut", "2026-12-03T11:00")),
    ("book: all details in one message", "ar", ["احجز لي تهذيب اللحية يوم السبت الساعة 12", "نعم"], ("beard", "2026-12-05T12:00")),
    ("book: step by step", "en", ["hi", "1", "tomorrow", "1"], ("haircut", "2026-12-03T09:00")),
    ("book: step by step", "en", ["I need an appointment", "beard", "saturday afternoon", "2"], ("beard", "2026-12-05T12:30")),
    ("book: step by step", "tr", ["Merhaba", "2", "yarın akşam", "1"], ("beard", "2026-12-03T17:00")),
    ("book: step by step", "tr", ["Randevu almak istiyorum", "saç kesimi", "cuma sabah", "3"], ("haircut", "2026-12-04T10:00")),
    ("book: step by step", "ar", ["مرحبا", "3", "بكرة", "1"], ("combo", "2026-12-03T09:00")),
    ("book: step by step", "ar", ["بدي موعد", "قص شعر", "السبت الصبح", "1"], ("haircut", "2026-12-05T10:00")),
    ("book: date as number", "en", ["haircut on 7/12 at 10:00", "yes"], ("haircut", "2026-12-07T10:00")),
    ("book: date as number", "tr", ["8.12.2026 saat 16:00 sakal", "evet"], ("beard", "2026-12-08T16:00")),
    ("book: closed day, then another", "en", ["haircut on sunday", "monday at 9am", "yes"], ("haircut", "2026-12-07T09:00")),
    ("book: closed day, then another", "tr", ["pazar günü saç kesimi", "pazartesi saat 10", "evet"], ("haircut", "2026-12-07T10:00")),
    ("book: says no, picks other time", "en", ["haircut tomorrow at 3pm", "no", "2"], ("haircut", "2026-12-03T09:30")),
    ("book: vague time", "en", ["can I get a haircut tomorrow after work", "1"], ("haircut", "2026-12-03T17:00")),
    ("book: vague time", "en", ["haircut sometime next week", "monday", "1"], ("haircut", "2026-12-07T09:00")),
    ("book: vague time", "en", ["need a trim for my beard asap", "today", "1"], ("beard", "2026-12-02T10:30")),
    ("cancel", "en", ["haircut tomorrow at 3pm", "yes", "cancel please", "yes"], None),
    ("cancel", "tr", ["yarın saat 3'te saç kesimi", "evet", "randevumu iptal etmek istiyorum", "evet"], None),
    ("cancel", "ar", ["قص شعر بكرة الساعة ٣", "نعم", "بدي الغي الحجز", "نعم"], None),
    ("reschedule", "en", ["haircut tomorrow at 3pm", "yes", "can I change my appointment", "friday at 10:00", "yes"], ("haircut", "2026-12-04T10:00")),
    ("reschedule", "tr", ["yarın 15:00 saç kesimi", "evet", "randevumu değiştirmek istiyorum", "cuma saat 10", "evet"], ("haircut", "2026-12-04T10:00")),
    ("reschedule", "ar", ["قص شعر بكرة الساعة ٣", "نعم", "بدي غير الموعد", "الجمعة الساعة ١٠", "نعم"], ("haircut", "2026-12-04T10:00")),
    # Harder, informal messages: typos, slang, no keywords. These were written after the
    # parser was finished and were not used to tune it.
    ("hard: informal / typos", "en", ["can u fit me in tmrw for a hair cut around 4", "1"], ("haircut", "2026-12-03T16:00")),
    ("hard: informal / typos", "en", ["need a haricut fri", "1"], ("haircut", "2026-12-04T09:00")),
    ("hard: informal / typos", "en", ["my beard is a mess, any time on saturday?", "1"], ("beard", "2026-12-05T10:00")),
    ("hard: informal / typos", "en", ["hair + beard thursday 5:30pm", "yes"], ("combo", "2026-12-03T17:30")),
    ("hard: informal / typos", "tr", ["yarin 5 gibi sac kestirmek istiyorum", "evet"], ("haircut", "2026-12-03T17:00")),
    ("hard: informal / typos", "tr", ["cumartesi öğleden sonra sakal için müsait misiniz", "1"], ("beard", "2026-12-05T12:00")),
    ("hard: informal / typos", "ar", ["ممكن موعد حلاقة شعر بكرا العصر", "1"], ("haircut", "2026-12-03T12:00")),
    ("hard: informal / typos", "ar", ["بدي ظبط دقني الجمعة", "1"], ("beard", "2026-12-04T09:00")),
]


def run_scenario(messages):
    with tempfile.TemporaryDirectory() as tmp:
        business = load_business()
        store = Store(Database(f"sqlite:///{Path(tmp) / 'eval.db'}"), business)
        bot = Bot(store, business)
        transcript = []
        for text in messages:
            transcript.append(("customer", text))
            for reply in bot.handle("eval", text, NOW):
                transcript.append(("bot", reply))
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
