import logging
from app.core.config import get_settings
from app.db.session import session_maker
from app.db import repositories as repo
from app.services.meeting.recall import RecallProvider
from app.services.ai.analysis import analyze_with_provider, format_transcript, AIError
from app.services.meeting.base import MeetingNotConfigured, MeetingProviderError
from app.core.i18n import t as _t

log = logging.getLogger(__name__)
_bot = None
def set_bot(bot): 
    global _bot; _bot = bot
def get_provider():
    s = get_settings(); return RecallProvider(s.recall_api_key, s.recall_api_base_url)

async def notify(telegram_id: int, text: str):
    if _bot is None: log.warning("notify without bot: %s", text[:100]); return
    try:
        for i in range(0, len(text), 4000):
            await _bot.send_message(telegram_id, text[i:i+4000])
    except Exception: log.exception("notify failed")

async def finalize_meeting(meeting_id: int, force: bool = False):
    s = get_settings()
    async with session_maker()() as session:
        m = await repo.get_meeting(session, meeting_id)
        if not m: return
        if m.final_report_sent_at and not force:
            log.info("finalize skipped: report already sent for meeting %s", meeting_id)
            return
        user = await repo.get_user_by_telegram(session, 0)  # placeholder replaced below
        from sqlalchemy import select
        from app.models.entities import User
        user = (await session.execute(select(User).where(User.id == m.user_id))).scalar_one()
        transcript = format_transcript(m.segments)
        try:
            analysis = await analyze_with_provider(s, transcript, m.language, "final")
            await repo.save_summary(session, m.id, "final", m.language, analysis)
            m.status = "done"
        except AIError as e:
            m.status = "done"; m.error_message = str(e); analysis = {"summary": f"(AI summary unavailable: {e})", "decisions": [], "tasks": [], "questions": [], "key_points": []}
            await repo.save_summary(session, m.id, "final", m.language, analysis)
        # duration + usage accounting + duplicate-report guard
        if m.segments:
            m.duration_minutes = max((seg.end_seconds or 0) for seg in m.segments) / 60.0
        from datetime import datetime, timezone
        m.final_report_sent_at = datetime.now(timezone.utc)
        m.ended_at = m.ended_at or datetime.now(timezone.utc)
        try:
            from app.services.limits import record_usage
            await record_usage(session, s.resolved_ai_provider or "unknown",
                               s.gemini_model if s.resolved_ai_provider == "gemini" else s.openai_chat_model,
                               kind="analysis", minutes=m.duration_minutes or 0,
                               tokens=len(transcript) // 4, user_id=m.user_id, meeting_id=m.id)
        except Exception:
            log.exception("usage recording failed")
        await session.commit()
        tid, title = user.telegram_id, m.title
    tasks = "\n".join(f"• {t['task']}" + (f" — {t['owner']}" if t.get('owner') else "") + (f" ({t['deadline']})" if t.get('deadline') else "") for t in analysis.get("tasks", []))
    extra = ""
    if analysis.get("risks"):
        extra += "\n\n⚠️ Risks\n" + "\n".join(f"• {x}" for x in analysis["risks"])
    if analysis.get("follow_up"):
        extra += "\n\n🔭 Follow-up\n" + "\n".join(f"• {x}" for x in analysis["follow_up"])
    await notify(tid, f"✅ Meeting finished: {title}\n\n📋 Summary\n{analysis.get('executive_summary') or analysis.get('summary','')}\n\n✅ Decisions\n" +
                 ("\n".join(f"• {d}" for d in analysis.get("decisions", [])) or "—") +
                 f"\n\n📌 Tasks\n{tasks or '—'}{extra}\n\nUse /meetings to export PDF/DOCX/TXT.")

async def live_summary(meeting_id: int):
    s = get_settings()
    async with session_maker()() as session:
        m = await repo.get_meeting(session, meeting_id)
        if not m or not m.segments: return
        from sqlalchemy import select
        from app.models.entities import User
        user = (await session.execute(select(User).where(User.id == m.user_id))).scalar_one()
        transcript = format_transcript(m.segments[-200:])
        try:
            analysis = await analyze_with_provider(s, transcript, m.language, "live")
        except AIError as e:
            log.warning("live summary failed: %s", e); return
        await repo.save_summary(session, m.id, "live", m.language, analysis)
        await session.commit(); tid = user.telegram_id
    await notify(tid, f"📝 Live notes\n{analysis.get('summary','')}")


async def start_live_meeting(user, platform: str, url: str, title: str = ""):
    """Create meeting record and ask provider agent to join.
    Returns (meeting_id, bot_or_none, error_or_none). Never fakes a join."""
    from app.core.url_validation import platform_label
    s = get_settings()
    async with session_maker()() as session:
        m = await repo.create_meeting(session, user, platform, url,
                                      title or f"{platform_label(platform)} meeting", True, user.language)
        await repo.audit(session, user.telegram_id, "meeting_create", f"meeting={m.id} platform={platform}")
        await session.commit(); mid = m.id
    webhook = f"{s.public_base_url.rstrip('/')}/webhooks/recall" if s.public_base_url else ""
    try:
        bot = await get_provider().create_bot(url, s.bot_name_in_meeting, webhook)
    except (MeetingNotConfigured, MeetingProviderError) as e:
        async with session_maker()() as session:
            m = await repo.get_meeting(session, mid)
            if m:
                m.status = "failed"; m.error_message = str(e); await session.commit()
        return mid, None, e
    async with session_maker()() as session:
        m = await repo.get_meeting(session, mid)
        m.provider = "recall"; m.provider_bot_id = bot.id; m.status = bot.status
        await session.commit()
    return mid, bot, None
