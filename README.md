# WhatsApp Booking Assistant

A WhatsApp chatbot that lets customers of a small service business (barber, salon, clinic)
**book, change and cancel appointments by chatting**, in **English, Turkish or Arabic**.
The owner gets one list of bookings and can take over any chat.

Built as the final project for **IE344 – Start-up Projects in Engineering** (Üsküdar University, Fall 2026).

- **Live demo:** https://ie344-booking-bot.vercel.app (web chat that talks to the same bot)
- **Owner dashboard:** `/admin`

![Web demo](docs/demo.png)

## Why

Most small businesses in Türkiye take bookings over WhatsApp by hand. The owner answers while working,
replies are slow, double bookings happen and late-night messages are lost. Booking websites exist,
but customers have to leave WhatsApp and fill in a form. This bot answers inside WhatsApp, 24/7,
checks real free times and confirms in seconds.

## How it works

```mermaid
flowchart LR
    C[Customer on WhatsApp] -->|message| M[Meta WhatsApp Cloud API]
    M -->|webhook POST /webhook| A[FastAPI app on Vercel]
    W[Web demo chat] -->|POST /api/chat| A
    A --> N[Message understanding<br/>rules + optional Gemini]
    A --> B[Conversation state machine]
    B --> D[(Postgres: bookings,<br/>chat state)]
    A -->|reply| M --> C
    K[Vercel Cron, daily] -->|/api/cron/reminders| A
```

1. **Understanding** (`bookingbot/nlu.py`) – a fast rule-based parser reads intent (book, cancel,
   change, my bookings, talk to a person), service, date, time and part of day in three languages.
   If `GEMINI_API_KEY` is set, Google Gemini also reads the message and fills in what the rules missed
   (typos, slang). If Gemini is down or out of quota, the rules still work.
2. **Conversation** (`bookingbot/bot.py`) – a small state machine per customer:
   ask for missing details → offer up to 3 free times → confirm → book. Short answers like
   “2” or “evet” are understood in context.
3. **Availability** (`bookingbot/store.py`) – free times come from the opening hours and existing
   bookings, so the bot never offers a taken slot. A unique index stops two customers from
   booking the same time at once.
4. **Channels** (`bookingbot/web.py`) – the WhatsApp webhook and the web demo call the same bot.

The shop itself (name, hours, services, prices) is configured in [`bookingbot/business.json`](bookingbot/business.json).

### Features

- Book, reschedule, cancel and list bookings
- English, Turkish and Arabic (replies in the customer's language)
- Closed days, “too far ahead”, full days (suggests the next free times)
- Hand-over to the owner (“I want to talk to a person”), back to the bot with “menu”
- Daily reminder for the next day's appointments
- Owner dashboard with cancel button (password protected)
- Webhook signature check and duplicate-message protection

## Project structure

```
api/index.py            Vercel entry point
bookingbot/
  bot.py                conversation logic
  nlu.py                message understanding (rules + Gemini)
  store.py              bookings, chat state, free slots
  db.py                 Postgres / SQLite access
  whatsapp.py           WhatsApp Cloud API (webhook parsing, sending)
  web.py                HTTP routes
  texts.py              reply texts in 3 languages
  business.json         the business profile
  static/               web demo + owner dashboard
scripts/evaluate.py     runs 34 scripted conversations and reports success
tests/                  unit and API tests (pytest)
```

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
uvicorn api.index:app --reload
```

Open http://localhost:8000 for the demo chat. Without `DATABASE_URL` a local `bookings.db` SQLite file is used.

```bash
pytest                      # 77 tests
python -m scripts.evaluate  # conversation success rate (add -v to see failed chats)
```

## Deploy on Vercel

1. Import this repository in Vercel (framework preset: **Other**).
2. **Storage → Create Database → Neon (Postgres)** and connect it to the project. This sets `DATABASE_URL`.
3. Add the environment variables from [`.env.example`](.env.example): at least `ADMIN_KEY` and `CRON_SECRET`,
   plus `GEMINI_API_KEY` for the AI parser.
4. Deploy. `/api/health` shows what is connected.

### Connect WhatsApp

1. Create an app at [developers.facebook.com](https://developers.facebook.com) → add **WhatsApp**.
2. From **API Setup** copy the temporary access token and the phone number ID into
   `WHATSAPP_TOKEN` and `WHATSAPP_PHONE_NUMBER_ID`. Copy the app secret (App settings → Basic) into `WHATSAPP_APP_SECRET`.
3. **Configuration → Webhook:** callback URL `https://<your-app>.vercel.app/webhook`, verify token = your
   `WHATSAPP_VERIFY_TOKEN`. Subscribe to the `messages` field.
4. Add your own number as a test recipient and send the test number a message.

> WhatsApp only allows free-text messages within 24 hours of the customer's last message.
> For reminders outside that window, create a message template with three variables
> (service, day, time), get it approved, and set `WHATSAPP_REMINDER_TEMPLATE`.

## Evaluation

`scripts/evaluate.py` replays 34 conversations (26 normal + 8 informal ones with typos and slang)
and checks the booking that ends up in the database.

| Scenario type | Rules only, first version | Rules only, now | Rules + Gemini (live) |
|---|---|---|---|
| Book (one message, step by step, numeric dates, closed day, vague time) | 20 / 20 | 20 / 20 | – |
| Cancel | 3 / 3 | 3 / 3 | – |
| Reschedule | 3 / 3 | 3 / 3 | – |
| Informal messages / typos | 3 / 8 | 6 / 8 | 7 / 8 |
| **Total** | **29 / 34 (85%)** | **32 / 34 (94%)** | |

The informal set was written after the first version of the parser and showed its weak spots:
typos (“haricut”, “tomorow”), short forms (“tmrw”) and “hair + beard”. Typo correction and these
keywords were added afterwards, so the “now” column is no longer a blind test. The Gemini column
was measured on the live site on 7 Dec 2026 with `gemini-3.5-flash-lite`.

The model is only called when the rules are missing something (for example no date), because it
is slower: about 1–4 s per reply, sometimes more on the free tier. If it times out, the rules answer alone.

## Limitations and next steps

- One business per deployment (multi-tenant setup is the next step for a paid product)
- No online payment or deposit yet (would reduce no-shows)
- Reminders run once a day (Vercel Hobby plan cron limit)
- Voice messages are ignored

## License

MIT
