import logging
from app.core.config import get_settings
from app.db.session import session_maker
from app.db import repositories as repo
from app.services.meeting.recall import RecallProvider
from app.services.ai.analysis import analyze_transcript, format_transcript, AIError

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

async def finalize_meeting(meeting_id: int):
    s = get_settings()
    async with session_maker()() as session:
        m = await repo.get_meeting(session, meeting_id)
        if not m: return
        user = await repo.get_user_by_telegram(session, 0)  # placeholder replaced below
        from sqlalchemy import select
        from app.models.entities import User
        user = (await session.execute(select(User).where(User.id == m.user_id))).scalar_one()
        transcript = format_transcript(m.segments)
        try:
            analysis = await analyze_transcript(s.openai_api_key, s.openai_chat_model, transcript, m.language, "final")
            await repo.save_summary(session, m.id, "final", m.language, analysis)
            m.status = "done"
        except AIError as e:
            m.status = "done"; m.error_message = str(e); analysis = {"summary": f"(AI summary unavailable: {e})", "decisions": [], "tasks": [], "questions": [], "key_points": []}
            await repo.save_summary(session, m.id, "final", m.language, analysis)
        await session.commit()
        tid, title = user.telegram_id, m.title
    tasks = "\n".join(f"• {t['task']}" + (f" — {t['owner']}" if t.get('owner') else "") + (f" ({t['deadline']})" if t.get('deadline') else "") for t in analysis.get("tasks", []))
    await notify(tid, f"✅ Meeting finished: {title}\n\n📋 Summary\n{analysis.get('summary','')}\n\n✅ Decisions\n" +
                 ("\n".join(f"• {d}" for d in analysis.get("decisions", [])) or "—") +
                 f"\n\n📌 Tasks\n{tasks or '—'}\n\nUse /meetings to export PDF/DOCX/TXT.")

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
            analysis = await analyze_transcript(s.openai_api_key, s.openai_chat_model, transcript, m.language, "live")
        except AIError as e:
            log.warning("live summary failed: %s", e); return
        await repo.save_summary(session, m.id, "live", m.language, analysis)
        await session.commit(); tid = user.telegram_id
    await notify(tid, f"📝 Live notes\n{analysis.get('summary','')}")
