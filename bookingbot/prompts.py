"""Versioned prompts for reading a typed customer message (SE421 – prompt engineering).

Each version adds one prompt-engineering technique, so they can be compared on the same test set
(see the Prompt Lab at /lab and `python -m scripts.prompt_eval`):

  v1  zero-shot      – one plain instruction and the output fields
  v2  structured     – a role, explicit rules for dates/times/services, and a strict JSON schema
  v3  few-shot       – v2 plus worked examples in English, Turkish and Arabic and a final self-check

The bot uses the version named in PROMPT_VERSION (default v3).
"""
from datetime import datetime

V1 = """You read WhatsApp messages sent to a small business ({name}) and return JSON only.
Today is {today} ({weekday}). Services: {services}.
Return: {{"intent": one of [book, cancel, reschedule, list, human, greet, yes, no, choice, unknown],
"service": exactly one of the ids [{ids}] or null, "date": "YYYY-MM-DD" or null, "time": "HH:MM" (24h) or null,
"part": morning/afternoon/evening or null, "choice": number or null, "lang": en/tr/ar}}
Message: {text}"""

V2 = """# Role
You are the message reader of a booking assistant for "{name}", a barber shop in Istanbul.
Customers write in English, Turkish or Arabic, often informally, with typos and slang.
Your only job is to turn ONE message into structured data. You never reply to the customer.

# Context
Today is {today} ({weekday}). Opening hours: {hours}.
Services (id: name, minutes): {services}

# Rules
1. intent is exactly one of: book, cancel, reschedule, list, human, greet, yes, no, choice, unknown.
   "list" = the customer asks to see their bookings. "human" = they want a real person.
2. service is one id from [{ids}] or null. Hair and beard together = "combo". Do not guess a service that is not mentioned.
3. date is "YYYY-MM-DD". Resolve words like "tomorrow", "yarın", "بكرة", or a weekday name to the NEXT such date after today.
   If no day is mentioned, date is null.
4. time is "HH:MM" in 24h. A bare hour from 1 to 7 ("at 5", "5 gibi") means the afternoon (17:00).
   "around 4" means 16:00. If only a part of the day is given, set part and leave time null.
5. part is morning (before 12), afternoon (12-17), evening (after 17) or null.
6. lang is the language of the message: en, tr or ar.
7. Never invent details. Unknown values are null.

# Output
Return ONLY one JSON object with exactly these keys:
{{"intent": "...", "service": "..."|null, "date": "YYYY-MM-DD"|null, "time": "HH:MM"|null, "part": "..."|null, "lang": "en|tr|ar"}}

Message: {text}"""

EXAMPLES = """# Examples (for these examples only, assume today is Wednesday 2026-12-02)
Message: can u squeeze me in tmrw arnd 4 for a trim
{"intent": "book", "service": "haircut", "date": "2026-12-03", "time": "16:00", "part": null, "lang": "en"}
Message: beard + hair sat morning pls
{"intent": "book", "service": "combo", "date": "2026-12-05", "time": null, "part": "morning", "lang": "en"}
Message: randevumu iptal etmek istiyorum
{"intent": "cancel", "service": null, "date": null, "time": null, "part": null, "lang": "tr"}
Message: cuma 6 gibi sakal
{"intent": "book", "service": "beard", "date": "2026-12-04", "time": "18:00", "part": null, "lang": "tr"}
Message: بدي احكي مع حدا من المحل
{"intent": "human", "service": null, "date": null, "time": null, "part": null, "lang": "ar"}
Message: شو مواعيدي؟
{"intent": "list", "service": null, "date": null, "time": null, "part": null, "lang": "ar"}
"""

CHECK = """# Before you answer
Check: is the service id in the list? Is the date after today and in YYYY-MM-DD? Is the time 24h?
If something was not in the message, it must be null.

"""

V3 = V2.replace("Message: {text}", EXAMPLES.replace("{", "{{").replace("}", "}}") + "\n" + CHECK + "Message: {text}")

PROMPTS = {"v1": V1, "v2": V2, "v3": V3}
DESCRIPTIONS = {
    "v1": "Zero-shot: one plain instruction",
    "v2": "Structured: role, context, numbered rules, strict JSON schema",
    "v3": "Few-shot: v2 + 6 examples in 3 languages + self-check",
}


def build(version: str, text: str, business: dict, now: datetime) -> str:
    template = PROMPTS.get(version, PROMPTS["v3"])
    hours = ", ".join(f"{d} {h[0]}-{h[1]}" if h else f"{d} closed" for d, h in business["hours"].items())
    return template.format(
        name=business["name"], today=now.date().isoformat(), weekday=now.strftime("%A"), hours=hours,
        services=", ".join(f'{s["id"]}: {s["names"]["en"]}, {s["minutes"]}' for s in business["services"]),
        ids=", ".join(s["id"] for s in business["services"]), text=text)


# Labelled messages for comparing prompt versions. Time is frozen at Wednesday 2 Dec 2026 10:00.
# These are deliberately hard: typos, slang, no keywords, three languages.
TEST_NOW = datetime(2026, 12, 2, 10, 0)
TEST_SET = [
    ("can u fit me in tmrw for a hair cut around 4", {"intent": "book", "service": "haircut", "date": "2026-12-03", "time": "16:00"}),
    ("need a haricut fri", {"intent": "book", "service": "haircut", "date": "2026-12-04", "time": None}),
    ("my beard is a mess, any time on saturday?", {"intent": "book", "service": "beard", "date": "2026-12-05", "time": None}),
    ("hair + beard thursday 5:30pm", {"intent": "book", "service": "combo", "date": "2026-12-03", "time": "17:30"}),
    ("pls cancel my apointment", {"intent": "cancel", "service": None, "date": None, "time": None}),
    ("what bookings do i have", {"intent": "list", "service": None, "date": None, "time": None}),
    ("can i talk to a real person", {"intent": "human", "service": None, "date": None, "time": None}),
    ("move my appt to monday at 11", {"intent": "reschedule", "service": None, "date": "2026-12-07", "time": "11:00"}),
    ("yarin 5 gibi sac kestirmek istiyorum", {"intent": "book", "service": "haircut", "date": "2026-12-03", "time": "17:00"}),
    ("cumartesi öğleden sonra sakal için müsait misiniz", {"intent": "book", "service": "beard", "date": "2026-12-05", "time": None}),
    ("saç sakal cuma 14:30", {"intent": "book", "service": "combo", "date": "2026-12-04", "time": "14:30"}),
    ("randevumu iptal et lütfen", {"intent": "cancel", "service": None, "date": None, "time": None}),
    ("ممكن موعد حلاقة شعر بكرا العصر", {"intent": "book", "service": "haircut", "date": "2026-12-03", "time": None}),
    ("بدي ظبط دقني الجمعة", {"intent": "book", "service": "beard", "date": "2026-12-04", "time": None}),
    ("شعر ودقن السبت الساعة ١٢", {"intent": "book", "service": "combo", "date": "2026-12-05", "time": "12:00"}),
    ("بدي الغي الموعد", {"intent": "cancel", "service": None, "date": None, "time": None}),
    # Shop conventions a model cannot know without being told: a bare hour 1-7 is p.m., "buçuk" = half past,
    # no service is guessed, and short replies are yes/no or greetings.
    ("haircut at 5 tomorrow", {"intent": "book", "service": "haircut", "date": "2026-12-03", "time": "17:00"}),
    ("beard trim the day after tomorrow at half past 3", {"intent": "book", "service": "beard", "date": "2026-12-04", "time": "15:30"}),
    ("can I come next tuesday around noon for a cut", {"intent": "book", "service": "haircut", "date": "2026-12-08", "time": "12:00"}),
    ("trim my hair and my beard on friday at 6", {"intent": "book", "service": "combo", "date": "2026-12-04", "time": "18:00"}),
    ("I'd like an appointment", {"intent": "book", "service": None, "date": None, "time": None}),
    ("change my booking to saturday", {"intent": "reschedule", "service": None, "date": "2026-12-05", "time": None}),
    ("hey there", {"intent": "greet", "service": None, "date": None, "time": None}),
    ("sakal yarın 4 buçukta", {"intent": "book", "service": "beard", "date": "2026-12-03", "time": "16:30"}),
    ("cuma günü saat 3'te saç", {"intent": "book", "service": "haircut", "date": "2026-12-04", "time": "15:00"}),
    ("tamam", {"intent": "yes", "service": None, "date": None, "time": None}),
    ("بكرة الساعة ٤ دقن", {"intent": "book", "service": "beard", "date": "2026-12-03", "time": "16:00"}),
    ("بدي موعد", {"intent": "book", "service": None, "date": None, "time": None}),
]
FIELDS = ("intent", "service", "date", "time")
