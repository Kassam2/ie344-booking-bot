"""Understanding customer messages.

parse() always runs a fast rule-based parser (English, Turkish, Arabic).
If GEMINI_API_KEY is set, an LLM also reads the message and fills in anything
the rules missed. The result is a small dict the bot can act on:

    {"intent": "book"|"cancel"|"reschedule"|"list"|"human"|"greet"|"yes"|"no"|"choice"|"unknown",
     "service": "haircut"|None, "date": "YYYY-MM-DD"|None, "time": "HH:MM"|None,
     "part": "morning"|"afternoon"|"evening"|None, "choice": int|None, "lang": "en"|"tr"|"ar"|None}
"""
import difflib
import json
import logging
import re
from datetime import date, datetime, timedelta

import httpx

from .config import settings

log = logging.getLogger(__name__)

ARABIC_RE = re.compile(r"[؀-ۿ]")
TURKISH_CHARS = set("çğışöüÇĞİŞÖÜ")
TURKISH_WORDS = {"merhaba", "randevu", "yarın", "yarin", "bugün", "bugun", "saat", "evet", "hayır", "hayir",
                 "iptal", "istiyorum", "sabah", "akşam", "aksam", "pazartesi", "salı", "cuma", "cumartesi"}

INTENT_WORDS = {
    "cancel": ["cancel", "iptal", "إلغاء", "الغاء", "الغي", "ألغي"],
    "reschedule": ["change", "move", "reschedule", "another time", "değiştir", "degistir", "ertele",
                   "başka saat", "تغيير", "غير الموعد", "تأجيل"],
    "list": ["my booking", "my appointment", "when is my", "randevum ne", "randevularım", "randevum",
             "موعدي", "حجزي", "مواعيدي"],
    "human": ["human", "person", "owner", "staff", "real person", "insan", "yetkili", "çalışan", "biriyle",
              "موظف", "شخص", "صاحب المحل"],
    "book": ["book", "appointment", "reserve", "slot", "available", "free", "randevu", "rezervasyon", "müsait",
             "musait", "boş", "حجز", "احجز", "موعد", "متاح", "فاضي"],
    "greet": ["hello", "hi", "hey", "selam", "merhaba", "salam", "مرحبا", "السلام", "اهلا", "أهلا"],
}
YES = {"yes", "y", "ok", "okay", "sure", "confirm", "evet", "tamam", "olur", "onay", "نعم", "اه", "أيوه", "ايوه",
       "تمام", "موافق", "اكيد", "أكيد"}
NO = {"no", "n", "nope", "hayır", "hayir", "yok", "لا", "كلا"}

WEEKDAYS = {
    0: ["monday", "mon", "pazartesi", "الاثنين", "الإثنين"],
    1: ["tuesday", "tue", "salı", "sali", "الثلاثاء"],
    2: ["wednesday", "wed", "çarşamba", "carsamba", "الأربعاء", "الاربعاء"],
    3: ["thursday", "thu", "perşembe", "persembe", "الخميس"],
    4: ["friday", "fri", "cuma", "الجمعة", "الجمعه"],
    5: ["saturday", "sat", "cumartesi", "السبت"],
    6: ["sunday", "sun", "pazar", "الأحد", "الاحد"],
}
TODAY = ["today", "bugün", "bugun", "اليوم"]
TOMORROW = ["tomorrow", "yarın", "yarin", "بكرة", "بكره", "غدا", "غداً", "بكرا"]
AFTER_TOMORROW = ["day after tomorrow", "öbür gün", "obur gun", "ertesi gün", "بعد بكرة", "بعد غد"]
PARTS = {
    "morning": ["morning", "sabah", "öğleden önce", "صباح", "الصبح", "صباحا"],
    "afternoon": ["afternoon", "öğleden sonra", "ogleden sonra", "öğlen", "بعد الظهر", "العصر", "الظهر"],
    "evening": ["evening", "tonight", "after work", "akşam", "aksam", "مساء", "المسا", "بالليل"],
}
# 14/12, 14/12/2026 or 14.12.2026 (a bare "14.30" is read as a time)
DATE_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b|\b(\d{1,2})\.(\d{1,2})\.(\d{2,4})\b")
ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def detect_lang(text: str) -> str | None:
    """Guess en/tr/ar. Returns None when the text has no letters (e.g. "14/12" or "2")."""
    if ARABIC_RE.search(text):
        return "ar"
    low = text.lower()
    if any(c in TURKISH_CHARS for c in text) or set(re.findall(r"\w+", low)) & TURKISH_WORDS:
        return "tr"
    return "en" if re.search(r"[a-z]", low) else None


def _has(text: str, words) -> bool:
    """True if any keyword appears in the text.

    Turkish adds suffixes to words ("randevu" -> "randevumu", "değiştir" -> "değiştirmek"),
    so keywords of 5+ letters also match as the start of a longer word.
    Short keywords ("hi", "sat") must match a whole word.
    """
    for w in words:
        if ARABIC_RE.search(w):
            if w in text:
                return True
            continue
        end = "" if len(w) >= 5 else r"(?!\w)"
        if re.search(r"(?<!\w)" + re.escape(w) + end, text):
            return True
    return False


def _parse_date(low: str, today: date):
    if _has(low, AFTER_TOMORROW):
        return today + timedelta(days=2)
    if _has(low, TOMORROW):
        return today + timedelta(days=1)
    if _has(low, TODAY):
        return today
    for wd, names in WEEKDAYS.items():
        if _has(low, names):
            delta = (wd - today.weekday()) % 7
            if "next" in low or "gelecek" in low or "القادم" in low:
                delta = delta or 7
            return today + timedelta(days=delta)
    m = DATE_RE.search(low)
    if m:
        g = m.groups()
        dd, mm, yy = g[0:3] if g[0] else g[3:6]
        d, mo = int(dd), int(mm)
        y = int(yy) if yy else today.year
        if y < 100:
            y += 2000
        try:
            result = date(y, mo, d)
        except ValueError:
            return None
        if not yy and result < today:
            result = date(y + 1, mo, d)
        return result
    return None


def _parse_time(low: str, part: str | None):
    low = DATE_RE.sub(" ", low)
    m = re.search(r"\b(\d{1,2})[:.](\d{2})\s*(am|pm)?\b", low)
    if m:
        h, mi, ap = int(m.group(1)), int(m.group(2)), m.group(3)
    else:
        m = re.search(r"\b(?:at|saat|around|الساعة|الساعه)\s*(\d{1,2})\s*(am|pm)?\b", low) or \
            re.search(r"\b(\d{1,2})\s*(am|pm)\b", low) or \
            re.search(r"(?:الساعة|الساعه)\s*(\d{1,2})", low)
        if not m:
            return None
        h, mi = int(m.group(1)), 0
        ap = m.group(2) if m.lastindex and m.lastindex >= 2 else None
    if ap == "pm" and h < 12:
        h += 12
    elif ap == "am" and h == 12:
        h = 0
    elif ap is None and 1 <= h <= 7:
        h += 12  # "at 5" in a shop context means 17:00
    elif ap is None and part in ("afternoon", "evening") and h < 12:
        h += 12
    if not (0 <= h <= 23 and 0 <= mi <= 59):
        return None
    return f"{h:02d}:{mi:02d}"


# Common short forms that typo matching cannot catch
SHORT_FORMS = {"tmrw": "tomorrow", "tmr": "tomorrow", "tmrow": "tomorrow", "2moro": "tomorrow",
               "2day": "today", "appt": "appointment", "pls": "please"}


def _vocabulary(business: dict) -> set[str]:
    words = set(TOMORROW) | set(TODAY) | YES
    for lists in (WEEKDAYS.values(), PARTS.values(), INTENT_WORDS.values()):
        for names in lists:
            words.update(names)
    for svc in business["services"]:
        words.update(svc["keywords"])
    return {w for w in words if len(w) >= 5 and " " not in w and not ARABIC_RE.search(w)}


def fix_typos(low: str, business: dict) -> str:
    """Replace misspelled words ("tomorow", "haricut") with the closest known keyword."""
    vocab = _vocabulary(business)

    def fix(m):
        word = m.group(0)
        if word in SHORT_FORMS:
            return SHORT_FORMS[word]
        if len(word) < 5 or word in vocab:
            return word
        close = difflib.get_close_matches(word, vocab, n=1, cutoff=0.8)
        return close[0] if close else word

    return re.sub(r"[a-zçğıöşü0-9]+", fix, low)


def rule_parse(text: str, business: dict, now: datetime) -> dict:
    raw = text.strip()
    low = fix_typos(raw.lower().translate(ARABIC_DIGITS), business)
    lang = detect_lang(raw)
    words = re.findall(r"\w+", low)
    out = {"intent": "unknown", "service": None, "date": None, "time": None, "part": None,
           "choice": None, "lang": lang}

    if re.fullmatch(r"\s*[1-9]\s*[.)]?\s*", low):
        out["intent"], out["choice"] = "choice", int(low.strip(" .)"))
        return out
    if low.strip(" .!") in YES or (words and len(words) <= 3 and words[0] in YES):
        out["intent"] = "yes"
    elif low.strip(" .!") in NO or (words and len(words) <= 2 and words[0] in NO):
        out["intent"] = "no"

    for part, names in PARTS.items():
        if _has(low, names):
            out["part"] = part
            break
    # longest keyword wins so "hair and beard" beats "hair"
    best = (0, None)
    for s in business["services"]:
        for kw in s["keywords"]:
            if len(kw) > best[0] and _has(low, [kw.lower()]):
                best = (len(kw), s["id"])
    out["service"] = best[1]
    d = _parse_date(low, now.date())
    out["date"] = d.isoformat() if d else None
    out["time"] = _parse_time(low, out["part"])

    if out["intent"] in ("yes", "no"):
        return out
    for intent in ("cancel", "reschedule", "list", "human", "book"):
        if _has(low, INTENT_WORDS[intent]):
            out["intent"] = intent
            break
    else:
        if out["service"] or out["date"] or out["time"]:
            out["intent"] = "book"
        elif _has(low, INTENT_WORDS["greet"]):
            out["intent"] = "greet"
    return out


LLM_PROMPT = """You read WhatsApp messages sent to a small business ({name}) and return JSON only.
Today is {today} ({weekday}). Services: {services}.
Return: {{"intent": one of [book, cancel, reschedule, list, human, greet, yes, no, choice, unknown],
"service": exactly one of the ids [{ids}] or null, "date": "YYYY-MM-DD" or null, "time": "HH:MM" (24h) or null,
"part": morning/afternoon/evening or null, "choice": number or null, "lang": en/tr/ar}}
Message: {text}"""


# Last LLM problem, shown on /api/ai-check so a broken key or model is easy to spot.
last_llm_error: str | None = None


def _llm_json(text: str) -> dict:
    data = json.loads(text)
    if isinstance(data, list):  # the model sometimes wraps the object in a list
        data = data[0] if data else {}
    if not isinstance(data, dict):
        raise ValueError(f"expected a JSON object, got {type(data).__name__}")
    return data


def llm_parse(text: str, business: dict, now: datetime) -> dict | None:
    global last_llm_error
    if not settings.gemini_api_key:
        return None
    prompt = LLM_PROMPT.format(
        name=business["name"], today=now.date().isoformat(), weekday=now.strftime("%A"),
        services=", ".join(f'{s["id"]} ({s["names"]["en"]})' for s in business["services"]),
        ids=", ".join(s["id"] for s in business["services"]), text=text)
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent"
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}
    try:
        try:
            r = httpx.post(url, headers={"x-goog-api-key": settings.gemini_api_key}, timeout=6, json=body)
        except httpx.TimeoutException:  # the free tier is sometimes slow; try once more
            r = httpx.post(url, headers={"x-goog-api-key": settings.gemini_api_key}, timeout=8, json=body)
        if r.status_code != 200:
            raise RuntimeError(f"Gemini HTTP {r.status_code}: {r.text[:200]}")
        parts = r.json()["candidates"][0]["content"]["parts"]
        result = _llm_json("".join(p.get("text", "") for p in parts if not p.get("thought")))
        last_llm_error = None
        return result
    except Exception as e:  # network, quota or bad JSON: fall back to rules
        last_llm_error = str(e)[:300]
        log.warning("LLM parse failed: %s", e)
        return None


def _valid(key: str, val, services: set) -> bool:
    if key == "service":
        return val in services
    if key == "date":
        return isinstance(val, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", val) is not None
    if key == "time":
        return isinstance(val, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", val) is not None
    if key == "part":
        return val in PARTS
    if key == "intent":
        return val in INTENT_WORDS or val == "unknown"
    return False


def parse(text: str, business: dict, now: datetime) -> dict:
    result = rule_parse(text, business, now)
    if result["intent"] in ("choice", "yes", "no"):
        return result  # short replies: rules are reliable and instant
    if result["intent"] == "book" and result["service"] and result["date"] and (result["time"] or result["part"]):
        return result  # nothing missing; skip the slower model call
    ai = llm_parse(text, business, now)
    if ai:
        services = {sv["id"] for sv in business["services"]}
        # Models sometimes answer with the service's name ("Beard trim") instead of its id.
        by_name = {n.lower(): sv["id"] for sv in business["services"] for n in sv["names"].values()}
        if isinstance(ai.get("service"), str):
            ai["service"] = by_name.get(ai["service"].lower(), ai["service"])
        for key in ("intent", "service", "date", "time", "part"):
            val = ai.get(key)
            if not val or not _valid(key, val, services):
                continue
            # The rules are exact for what they find, so the model only fills gaps.
            # Services are the exception: "hair + beard" or a typo can fool a keyword match.
            if key == "service" or result.get(key) in (None, "unknown"):
                result[key] = val
    return result
