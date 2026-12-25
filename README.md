# WhatsApp Booking Assistant

A WhatsApp booking assistant for small service businesses (barber, salon, clinic).
Customers **book, change and cancel appointments by tapping buttons** inside WhatsApp:
Book → service → day → time → Confirm. The demo shop replies in **English**; typed Turkish and Arabic messages are still understood.
The owner gets one list of bookings and can take over any chat.

Built as one combined final project for **IE344 – Start-up Projects in Engineering**, **SE421 – Prompt Engineering**
and **SE423 – Introduction to Agent AI** (Üsküdar University, Fall 2026):

| Part | Course | Page |
|---|---|---|
| Button bot on WhatsApp, owner page, business model | IE344 | `/` and `/admin` |
| Prompt Lab: three prompt versions compared on a labelled test set | SE421 | `/lab` |
| AI agent mode: Gemini agent with tools, memory and guardrails | SE423 | `/agent` |

- **Live demo:** https://ie344-booking-bot.vercel.app
- **Owner dashboard:** `/admin`

![Web demo](docs/demo.png)

## Why

Most small businesses in Türkiye take bookings over WhatsApp by hand. The owner answers while working,
replies are slow, double bookings happen and late-night messages are lost. Booking websites exist,
but customers have to leave WhatsApp and fill in a form. This bot answers inside WhatsApp, 24/7,
only offers times that are really free, and confirms in seconds.

**Why buttons and not free chat?** An early version understood free text only. Testing showed that
typos and slang broke it. With buttons the customer can only choose valid options, so every tap is
understood exactly. Typing still works as a shortcut (“haircut tomorrow at 5”) for people who prefer it.

## How it works

```mermaid
flowchart LR
    C[Customer on WhatsApp] -->|message| M[Meta WhatsApp Cloud API]
    M -->|webhook POST /webhook| A[FastAPI app on Vercel]
    W[Web demo chat] -->|POST /api/chat| A
    A --> N[Typed shortcut<br/>rules + optional Gemini]
    A --> B[Button flow<br/>service → day → time → confirm]
    B --> D[(Postgres: bookings,<br/>chat state)]
    A -->|reply| M --> C
    K[Vercel Cron, daily] -->|/api/cron/reminders| A
```

1. **Button flow** (`bookingbot/bot.py`) – every reply can carry buttons. Each button's id holds its
   own data (for example `day:2026-12-08` or `ok:2026-12-08T15:00`), so a tap needs no guessing, and
   an old button tapped later is checked again before anything is booked.
2. **WhatsApp formats** (`bookingbot/whatsapp.py`) – up to 3 options are sent as reply buttons, more
   (days, times) as a WhatsApp list.
3. **Typed shortcut** (`bookingbot/nlu.py`) – a rule-based parser with typo correction reads service,
   date, time and part of day in three languages and jumps to the right screen. If `GEMINI_API_KEY` is
   set, Google Gemini fills in what the rules missed. Typed numbers pick the matching button.
4. **Availability** (`bookingbot/store.py`) – free times come from the opening hours and existing
   bookings. A unique index stops two customers from booking the same time at once.

5. **Prompt Lab** (`bookingbot/prompts.py`, `/lab`) – the parser prompt comes in three versions:
   v1 zero-shot, v2 structured (role, rules, JSON schema), v3 few-shot with examples in three languages and a self-check.
   `python -m scripts.prompt_eval` (or the Lab page) scores each version on 28 hard, labelled messages.
   `PROMPT_VERSION` picks the one the bot uses (default `v3`).
6. **AI agent mode** (`bookingbot/agent.py`, `/agent`) – a Gemini function-calling agent in a ReAct loop with six tools
   (`list_services`, `find_free_times`, `book_appointment`, `my_bookings`, `cancel_booking`, `handoff_to_human`).
   The chat, including tool calls, is saved as memory. Guardrails are checked in code: only real free times,
   own bookings only, no booking or cancelling without the customer's "yes", at most 6 steps per message.
   Every step is shown as a trace next to the chat.

The shop itself (name, hours, services, prices) is configured in [`bookingbot/business.json`](bookingbot/business.json).

### Features

- Book, change and cancel by tapping; “My bookings” lists upcoming appointments
- Replies in English (`reply_language` in `business.json`); English, Turkish and Arabic can be turned on
- Only free times are shown; closed days are skipped; a time taken by someone else meanwhile is caught
- Hand-over to the shop (“Talk to the shop”), back to the bot with “Main menu”
- Daily reminder for the next day's appointments
- Owner page (`/admin`, password protected) with all bookings and a cancel button
- Webhook signature check and duplicate-message protection

## Project structure

```
api/index.py            Vercel entry point
bookingbot/
  bot.py                button flow and conversation logic
  nlu.py                typed-message shortcut (rules + Gemini)
  store.py              bookings, chat state, free slots
  db.py                 Postgres / SQLite access
  whatsapp.py           WhatsApp Cloud API (webhook parsing, sending)
  web.py                HTTP routes
  texts.py              reply texts in 3 languages
  business.json         the business profile
  static/               web demo + owner dashboard
scripts/evaluate.py     replays 34 typed conversations and reports success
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
pytest                      # 79 tests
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

Tapping buttons cannot be misunderstood, so the evaluation tests the harder case: a customer who
only **types**. `scripts/evaluate.py` replays 34 typed conversations in three languages (booking,
step-by-step answers with numbers, closed days, cancelling, changing, and 8 informal messages with
typos and slang) and checks the booking that ends up in the database.

| Scenario type | Passed |
|---|---|
| Booking (one message, step by step, numeric dates, closed day, vague time) | 20 / 20 |
| Cancel | 3 / 3 |
| Change time | 3 / 3 |
| Informal messages / typos (rules only) | 6 / 8 |
| **Total** | **32 / 34 (94%)** |

With Gemini switched on (live site, 7 Dec 2026, `gemini-3.5-flash-lite`), 7 of the 8 informal
messages were understood. The informal set guided the typo correction, so it is not a blind test.

## Limitations and next steps

- One business per deployment (multi-tenant setup is the next step for a paid product)
- No online payment or deposit yet (would reduce no-shows)
- Reminders run once a day (Vercel Hobby plan cron limit)
- Voice messages are ignored

## License

MIT
