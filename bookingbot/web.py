"""HTTP layer (FastAPI): WhatsApp webhook, web demo chat, owner dashboard and cron."""
import hmac
import logging
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import lab, nlu, prompts, whatsapp
from .agent import BookingAgent
from .bot import Bot
from .config import Settings, load_business
from .config import settings as default_settings
from .db import Database
from .store import Store
from .texts import day_label, t

STATIC = Path(__file__).resolve().parent / "static"
log = logging.getLogger("bookingbot")


class AgentIn(BaseModel):
    session: str = Field(min_length=4, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    text: str = Field(min_length=1, max_length=500)


class LabIn(BaseModel):
    text: str = Field(min_length=1, max_length=300)


class ChatIn(BaseModel):
    session: str = Field(min_length=4, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    text: str | None = Field(default=None, min_length=1, max_length=1000)
    payload: str | None = Field(default=None, max_length=100)  # id of a tapped button


def create_app(settings: Settings | None = None, business: dict | None = None,
               clock: Callable[[], datetime] | None = None) -> FastAPI:
    """Build the app. `clock` lets tests freeze time; by default it is the business's local time."""
    settings = settings or default_settings
    business = business or load_business()
    store = Store(Database(settings.database_url), business)
    bot = Bot(store, business)
    agent = BookingAgent(store, business)
    app = FastAPI(title="WhatsApp Booking Assistant", docs_url=None, redoc_url=None)
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    def now() -> datetime:
        if clock:
            return clock()
        return datetime.now(business["tz"]).replace(tzinfo=None, second=0, microsecond=0)

    def require_admin(x_admin_key: str = Header(default="")):
        if not settings.admin_key or not hmac.compare_digest(x_admin_key, settings.admin_key):
            raise HTTPException(401, "Wrong or missing admin key")

    # ---------- pages ----------
    @app.get("/", include_in_schema=False)
    def demo_page():
        return FileResponse(STATIC / "index.html")

    @app.get("/admin", include_in_schema=False)
    def admin_page():
        return FileResponse(STATIC / "admin.html")

    @app.get("/agent", include_in_schema=False)
    def agent_page():
        return FileResponse(STATIC / "agent.html")

    @app.get("/lab", include_in_schema=False)
    def lab_page():
        return FileResponse(STATIC / "lab.html")

    @app.get("/api/health")
    def health():
        return {"ok": True, "business": business["name"],
                "database": "postgres" if store.db.is_postgres else "sqlite",
                "ai": bool(settings.gemini_api_key), "whatsapp": bool(settings.wa_token)}

    @app.get("/api/ai-check", dependencies=[Depends(require_admin)])
    def ai_check(text: str = "can u fit me in tmrw for a hair cut around 4"):
        """Owner tool: shows what Gemini returns for a message, or why it failed."""
        result = nlu.llm_parse(text, business, now())
        return {"configured": bool(settings.gemini_api_key), "model": settings.gemini_model,
                "result": result, "error": nlu.last_llm_error}

    @app.get("/api/business")
    def business_info():
        return {"name": business["name"], "hours": business["hours"],
                "services": [{k: s[k] for k in ("id", "names", "minutes", "price")} for s in business["services"]]}

    # ---------- web demo: same bot, without WhatsApp ----------
    @app.post("/api/chat")
    def chat(msg: ChatIn):
        if not (msg.text or msg.payload):
            raise HTTPException(422, "Send text or payload")
        replies = bot.handle(f"web-{msg.session}", msg.text, now(), payload=msg.payload)
        return {"replies": [r.to_dict() for r in replies]}

    # ---------- AI agent mode (Gemini + tools) ----------
    @app.post("/api/agent")
    def agent_chat(msg: AgentIn):
        if not settings.gemini_api_key:
            raise HTTPException(503, "The AI agent needs GEMINI_API_KEY")
        return agent.run(f"agent-{msg.session}", msg.text, now())

    # ---------- Prompt Lab ----------
    @app.get("/api/lab/prompts")
    def lab_prompts():
        return {"active": settings.prompt_version,
                "versions": [{"version": v, "description": prompts.DESCRIPTIONS[v],
                              "prompt": prompts.build(v, "<customer message>", business, now())} for v in prompts.PROMPTS],
                "test_set": [{"text": t_, "expected": e} for t_, e in prompts.TEST_SET]}

    @app.post("/api/lab/parse")
    def lab_parse(msg: LabIn):
        if not settings.gemini_api_key:
            raise HTTPException(503, "The Prompt Lab needs GEMINI_API_KEY")
        out = [lab.parse_with(v, msg.text, business, now()) for v in prompts.PROMPTS]
        return {"rules": nlu.rule_parse(msg.text, business, now()), "versions": out}

    @app.post("/api/lab/evaluate/{version}")
    def lab_evaluate(version: str):
        if version not in prompts.PROMPTS:
            raise HTTPException(404, "Unknown prompt version")
        if not settings.gemini_api_key:
            raise HTTPException(503, "The Prompt Lab needs GEMINI_API_KEY")
        return lab.evaluate(version, business)

    # ---------- WhatsApp webhook ----------
    @app.get("/webhook", response_class=PlainTextResponse)
    def verify(mode: str = Query("", alias="hub.mode"), token: str = Query("", alias="hub.verify_token"),
               challenge: str = Query("", alias="hub.challenge")):
        if mode == "subscribe" and settings.wa_verify_token and token == settings.wa_verify_token:
            return challenge
        raise HTTPException(403, "Verification failed")

    @app.post("/webhook")
    async def receive(request: Request):
        body = await request.body()
        if not whatsapp.signature_ok(body, request.headers.get("x-hub-signature-256")):
            raise HTTPException(401, "Bad signature")
        for m in whatsapp.extract_messages(await request.json()):
            if m["id"] and not store.first_time_seen(m["id"]):
                continue
            for reply in bot.handle(m["phone"], m["text"], now(), name=m["name"], payload=m["payload"]):
                lang = store.get_state(m["phone"]).get("lang", "en")
                whatsapp.send_reply(m["phone"], reply, t("btn_choose", lang))
        return {"ok": True}  # always 200 so Meta does not keep retrying

    # ---------- owner dashboard API ----------
    @app.get("/api/bookings", dependencies=[Depends(require_admin)])
    def bookings():
        rows = store.all_upcoming(now())
        return [{**r, "service_name": bot.services[r["service"]]["names"]["en"],
                 "day": day_label(datetime.fromisoformat(r["start_at"]), "en")} for r in rows]

    @app.post("/api/bookings/{booking_id}/cancel", dependencies=[Depends(require_admin)])
    def cancel(booking_id: int):
        if not store.get_booking(booking_id):
            raise HTTPException(404, "No such booking")
        store.cancel_booking(booking_id)
        return {"ok": True}

    # ---------- reminders (called daily by Vercel Cron) ----------
    @app.get("/api/cron/reminders")
    def reminders(authorization: str = Header(default="")):
        if not settings.cron_secret or not hmac.compare_digest(authorization, f"Bearer {settings.cron_secret}"):
            raise HTTPException(401, "Unauthorized")
        sent = 0
        for row in store.due_reminders(now(), hours=28):
            if row["phone"].startswith("web-"):
                store.mark_reminded(row["id"])
                continue
            if settings.wa_reminder_template:
                start = datetime.fromisoformat(row["start_at"])
                ok = whatsapp.send_template(row["phone"], settings.wa_reminder_template, "en",
                                            [bot.services[row["service"]]["names"]["en"],
                                             day_label(start, "en"), f"{start:%H:%M}"])
            else:
                ok = whatsapp.send_text(row["phone"], bot.reminder_text(row))
            if ok:
                store.mark_reminded(row["id"])
                sent += 1
        return {"sent": sent}

    return app
