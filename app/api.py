import hashlib, hmac, json, logging
from fastapi import FastAPI, Request, Header, HTTPException
from app.core.config import get_settings
from app.db.session import check_db, session_maker
from app.db import repositories as repo
from app.services.meeting.recall import parse_webhook
from app.services.orchestrator import finalize_meeting, notify

log = logging.getLogger(__name__)
app = FastAPI(title="GLOBAL MEETING AI")
try:
    from app.admin.routes import router as admin_router
    app.include_router(admin_router)
except Exception:  # admin panel must never break health/webhook
    log.exception("admin panel failed to load")

@app.get("/health")
async def health():
    db = await check_db()
    return {"status": "ok" if db else "degraded", "database": db, "service": "global-meeting-ai"}

@app.get("/")
async def root():
    return {"service": "GLOBAL MEETING AI", "health": "/health", "webhook": "/webhooks/recall", "admin": "/admin"}

@app.post("/webhooks/recall")
async def recall_webhook(request: Request, x_webhook_secret: str = Header(default="")):
    s = get_settings()
    if s.recall_webhook_secret and not hmac.compare_digest(x_webhook_secret or "", s.recall_webhook_secret):
        # Recall may sign differently per account; secret header is our documented check.
        log.warning("webhook secret mismatch")
        raise HTTPException(status_code=401, detail="invalid webhook secret")
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="invalid JSON")
    # Idempotency: identical provider events are processed once only.
    event_key = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()
    async with session_maker()() as session:
        from sqlalchemy import select
        from app.models.entities import ProcessedWebhookEvent
        seen = (await session.execute(select(ProcessedWebhookEvent).where(
            ProcessedWebhookEvent.event_key == event_key))).scalar_one_or_none()
        if seen:
            return {"ok": True, "duplicate": True}
        session.add(ProcessedWebhookEvent(event_key=event_key,
                                          event_type=str(payload.get("event", ""))[:128]))
        await session.commit()
    parsed = parse_webhook(payload)
    log.info("recall webhook event=%s bot=%s", parsed["event"], parsed["bot_id"])
    if not parsed["bot_id"]:
        return {"ok": True, "ignored": "no bot id"}
    finalize_id = None
    async with session_maker()() as session:
        m = await repo.get_meeting_by_provider(session, parsed["bot_id"])
        if not m: return {"ok": True, "ignored": "unknown bot"}
        for seg in parsed["segments"]:
            await repo.add_segment(session, m.id, seg["speaker"], seg["text"], seg["start"], seg["end"])
        if parsed["status"]:
            m.status = parsed["status"]
            if parsed["status"] in ("done", "processing"):
                finalize_id = m.id
        await session.commit()
        user_id, mid, status = m.user_id, m.id, m.status
    if parsed["segments"]:
        async with session_maker()() as session:
            from sqlalchemy import select
            from app.models.entities import User
            user = (await session.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
        if user:
            txt = "\n".join(f"{seg['speaker']}: {seg['text']}" for seg in parsed["segments"])
            await notify(user.telegram_id, f"🎙 Live transcript (#{mid})\n{txt[:3500]}")
    if finalize_id:
        # Pull full transcript from provider if segments are missing, then report.
        from app.services.orchestrator import get_provider
        try:
            segs = await get_provider().get_transcript(parsed["bot_id"])
            if segs:
                async with session_maker()() as session:
                    m = await repo.get_meeting(session, finalize_id)
                    if m and not m.segments:
                        for seg in segs: await repo.add_segment(session, finalize_id, seg["speaker"], seg["text"], seg["start"], seg["end"])
                        await session.commit()
        except Exception: log.exception("transcript pull failed")
        await finalize_meeting(finalize_id)
    return {"ok": True, "meeting_id": mid, "status": status}
