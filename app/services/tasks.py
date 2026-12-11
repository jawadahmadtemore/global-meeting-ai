import asyncio, logging
from datetime import datetime, timezone
from app.db.session import session_maker
from app.db import repositories as repo
from app.services.orchestrator import get_provider, finalize_meeting, live_summary, start_live_meeting, notify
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


async def schedule_loop(interval=30):
    """Start due scheduled meetings (consent was captured at scheduling)."""
    from app.core.config import get_settings
    from app.core.i18n import t as _t
    while True:
        try:
            now = datetime.now(timezone.utc)
            async with session_maker()() as session:
                due = await repo.due_schedules(session, now)
                items = [(sm.id, sm.user_id, sm.platform, sm.meeting_url, sm.title, sm.consent_confirmed)
                         for sm in due]
            for sid, user_id, platform, url, title, consent in items:
                async with session_maker()() as session:
                    from sqlalchemy import select
                    from app.models.entities import User, ScheduledMeeting
                    user = (await session.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
                    sm = (await session.execute(select(ScheduledMeeting).where(
                        ScheduledMeeting.id == sid))).scalar_one_or_none()
                    if not user or not sm or sm.status != "pending":
                        continue
                    if not consent:
                        sm.status = "failed"; sm.error_message = "Consent was not confirmed."
                        await session.commit(); continue
                    sm.status = "started"; await session.commit()
                    lang, tid = user.language, user.telegram_id
                await notify(tid, _t(lang, "scheduled_starting"))
                mid, bot, error = await start_live_meeting(user, platform, url, title)
                async with session_maker()() as session:
                    from sqlalchemy import select
                    from app.models.entities import ScheduledMeeting
                    sm = (await session.execute(select(ScheduledMeeting).where(
                        ScheduledMeeting.id == sid))).scalar_one_or_none()
                    if sm:
                        sm.meeting_id = mid
                        if error:
                            sm.status = "failed"; sm.error_message = str(error)
                        await session.commit()
                if error:
                    await notify(tid, _t(lang, "join_failed", error=str(error)))
                elif bot:
                    await notify(tid, _t(lang, "joining", id=mid, status=bot.status,
                                         minutes=user.summary_interval_minutes))
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("schedule loop error")
        await asyncio.sleep(interval)

async def reminder_loop(interval=3600):
    """Send Telegram reminders for action items nearing their deadline."""
    from app.core.config import get_settings
    from app.core.i18n import t as _t
    from app.core.scheduling import format_local
    from app.services.reminders import reminder_due
    while True:
        try:
            s = get_settings()
            now = datetime.now(timezone.utc)
            async with session_maker()() as session:
                rows = await repo.due_reminders(session, now, s.reminder_hours_before)
                pending = []
                for item, meeting, user in rows:
                    if reminder_due(item.deadline_at, item.reminded_at, now, s.reminder_hours_before):
                        pending.append((item.id, item.task, item.owner, item.deadline,
                                        item.deadline_at, meeting.id, user.telegram_id, user.language))
                for pid, *_ in pending:
                    from sqlalchemy import select
                    from app.models.entities import ActionItem
                    item = (await session.execute(select(ActionItem).where(
                        ActionItem.id == pid))).scalar_one_or_none()
                    if item:
                        item.reminded_at = now
                await session.commit()
            for _pid, task, owner, deadline, deadline_at, mid, tid, lang in pending:
                owner_part = f" — {owner}" if owner else ""
                when = deadline or format_local(deadline_at, s.timezone)
                await notify(tid, _t(lang, "reminder", task=task, owner=owner_part,
                                     deadline=when, id=mid))
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("reminder loop error")
        await asyncio.sleep(interval)
