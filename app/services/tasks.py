import asyncio, logging
from datetime import datetime, timezone
from app.db.session import session_maker
from app.db import repositories as repo
from app.services.orchestrator import get_provider, finalize_meeting, live_summary
from app.services.meeting.base import MeetingProviderError

log = logging.getLogger(__name__)
_last_summary = {}

async def polling_loop(interval=60):
    """Fallback when webhooks are not configured: poll provider status/transcript."""
    while True:
        try:
            async with session_maker()() as session:
                meetings = await repo.active_meetings(session)
                ids = [(m.id, m.provider_bot_id, m.status) for m in meetings if m.provider_bot_id]
            provider = get_provider()
            for mid, bot_id, _ in ids:
                try:
                    bot = await provider.get_bot(bot_id)
                except MeetingProviderError as e:
                    log.warning("poll bot %s: %s", bot_id, e); continue
                async with session_maker()() as session:
                    m = await repo.get_meeting(session, mid)
                    if not m: continue
                    old = m.status; m.status = bot.status
                    if bot.status in ("done", "processing") and old not in ("done", "processing"):
                        segs = await provider.get_transcript(bot_id)
                        if segs and not m.segments:
                            for s in segs: await repo.add_segment(session, mid, s["speaker"], s["text"], s["start"], s["end"])
                        m.ended_at = datetime.now(timezone.utc)
                    await session.commit()
                if bot.status in ("done", "processing"):
                    await finalize_meeting(mid)
                else:
                    # live summary per user interval
                    async with session_maker()() as session:
                        m = await repo.get_meeting(session, mid)
                        from sqlalchemy import select
                        from app.models.entities import User
                        user = (await session.execute(select(User).where(User.id == m.user_id))).scalar_one() if m else None
                        mins = user.summary_interval_minutes if user else 5
                    now = asyncio.get_event_loop().time()
                    if now - _last_summary.get(mid, 0) >= mins * 60:
                        _last_summary[mid] = now; await live_summary(mid)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("polling loop error")
        await asyncio.sleep(interval)

async def retention_loop(interval=86400):
    while True:
        try:
            async with session_maker()() as session:
                n = await repo.cleanup_retention(session); await session.commit()
                if n: log.info("retention cleanup deleted %s meetings", n)
        except asyncio.CancelledError: raise
        except Exception: log.exception("retention loop error")
        await asyncio.sleep(interval)
