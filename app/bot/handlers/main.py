import logging
from datetime import datetime, timezone
from aiogram import Router, F, Bot
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, BufferedInputFile
from app.core.config import get_settings
from app.core.url_validation import validate_meeting_url, platform_label
from app.core.languages import language_name
from app.core.i18n import t
from app.core.scheduling import parse_schedule_datetime, format_local
from app.db.session import session_maker
from app.db import repositories as repo
from app.bot.keyboards.menus import (main_menu, consent_keyboard, schedule_consent_keyboard,
    schedule_actions, language_keyboard, meeting_actions, settings_keyboard, admin_keyboard)
from app.services.meeting.base import MeetingNotConfigured, MeetingProviderError
from app.services.orchestrator import get_provider, finalize_meeting, start_live_meeting
from app.services.transcription.provider import transcribe_with_provider
from app.services.transcription.openai_transcribe import TranscriptionError
from app.services.ai.analysis import format_transcript, translate_with_provider, AIError
from app.services.ai.qa import select_excerpts, answer_question
from app.reports.export import export_pdf, export_docx, export_txt, build_report_text

log = logging.getLogger(__name__)
router = Router()

class NewMeeting(StatesGroup):
    waiting_url = State(); waiting_consent = State()
class ScheduleMeeting(StatesGroup):
    waiting_url = State(); waiting_time = State(); waiting_consent = State()
class Ask(StatesGroup):
    waiting_question = State()
class Search(StatesGroup):
    waiting_query = State()
class Broadcast(StatesGroup):
    waiting_text = State()

async def _user(message_or_cb):
    s = get_settings(); tg = message_or_cb.from_user
    async with session_maker()() as session:
        u = await repo.get_or_create_user(session, tg, s.default_language, s.summary_interval_minutes, s.retention_days)
        await session.commit(); await session.refresh(u); return u

def _denied(uid): return not get_settings().is_allowed(uid)

@router.message(CommandStart())
async def start(msg: Message):
    if _denied(msg.from_user.id):
        u = await _user(msg); await msg.answer(t(u.language, "denied")); return
    u = await _user(msg); s = get_settings()
    note = "" if s.recall_api_key else t(u.language, "live_not_configured")
    await msg.answer(t(u.language, "welcome", name=msg.from_user.first_name or "",
                       language=language_name(u.language)) + note + "\n\n" + t(u.language, "help"),
                     reply_markup=main_menu(s.is_admin(msg.from_user.id), u.language))

@router.message(Command("help"))
async def help_cmd(msg: Message):
    u = await _user(msg)
    await msg.answer(t(u.language, "help"), reply_markup=main_menu(get_settings().is_admin(msg.from_user.id), u.language))

@router.message(Command("cancel"))
async def cancel(msg: Message, state: FSMContext):
    u = await _user(msg); await state.clear()
    await msg.answer(t(u.language, "cancelled"), reply_markup=main_menu(get_settings().is_admin(msg.from_user.id), u.language))

@router.message(Command("newmeeting"))
async def newmeeting(msg: Message, state: FSMContext):
    u = await _user(msg)
    if _denied(msg.from_user.id): await msg.answer(t(u.language, "denied")); return
    await state.set_state(NewMeeting.waiting_url)
    await msg.answer(t(u.language, "send_link"))

@router.message(NewMeeting.waiting_url)
async def got_url(msg: Message, state: FSMContext):
    u = await _user(msg)
    platform, result = validate_meeting_url(msg.text or "")
    if not platform:
        await msg.answer(t(u.language, "invalid_link", error=result)); return
    await state.update_data(platform=platform, url=result)
    await state.set_state(NewMeeting.waiting_consent)
    await msg.answer(t(u.language, "consent_required", platform=platform_label(platform)),
                     reply_markup=consent_keyboard(u.language))

@router.callback_query(F.data == "consent_no")
async def consent_no(cb: CallbackQuery, state: FSMContext):
    u = await _user(cb); await state.clear()
    await cb.message.answer(t(u.language, "consent_no")); await cb.answer()

@router.callback_query(F.data == "consent_yes")
async def consent_yes(cb: CallbackQuery, state: FSMContext):
    data = await state.get_data(); await state.clear()
    u = await _user(cb)
    if not data.get("url"):
        await cb.message.answer(t(u.language, "session_expired")); await cb.answer(); return
    mid, bot, error = await start_live_meeting(u, data["platform"], data["url"])
    if isinstance(error, MeetingNotConfigured):
        await cb.message.answer(t(u.language, "join_not_configured", error=str(error), id=mid))
    elif error:
        await cb.message.answer(t(u.language, "join_failed", error=str(error)))
    else:
        await cb.message.answer(t(u.language, "joining", id=mid, status=bot.status,
                                  minutes=u.summary_interval_minutes),
                                reply_markup=meeting_actions(mid, active=True, lang=u.language))
    await cb.answer()

# --- v1.1: scheduling ---
@router.message(Command("schedule"))
async def schedule_cmd(msg: Message, state: FSMContext):
    u = await _user(msg)
    if _denied(msg.from_user.id): await msg.answer(t(u.language, "denied")); return
    await state.set_state(ScheduleMeeting.waiting_url)
    await msg.answer(t(u.language, "schedule_send_link"))

@router.message(ScheduleMeeting.waiting_url)
async def schedule_got_url(msg: Message, state: FSMContext):
    u = await _user(msg)
    platform, result = validate_meeting_url(msg.text or "")
    if not platform:
        await msg.answer(t(u.language, "invalid_link", error=result)); return
    await state.update_data(platform=platform, url=result)
    await state.set_state(ScheduleMeeting.waiting_time)
    await msg.answer(t(u.language, "schedule_send_time", platform=platform_label(platform)))

@router.message(ScheduleMeeting.waiting_time)
async def schedule_got_time(msg: Message, state: FSMContext):
    u = await _user(msg); s = get_settings()
    try:
        when = parse_schedule_datetime(msg.text or "", s.timezone)
    except ValueError as e:
        await msg.answer(t(u.language, "schedule_bad_time", error=str(e))); return
    if when <= datetime.now(timezone.utc):
        await msg.answer(t(u.language, "schedule_past")); return
    await state.update_data(scheduled_at=when.isoformat())
    await state.set_state(ScheduleMeeting.waiting_consent)
    await msg.answer(t(u.language, "schedule_consent", when=format_local(when, s.timezone)),
                     reply_markup=schedule_consent_keyboard(u.language))

@router.callback_query(F.data == "schedule_consent_yes")
async def schedule_consent_yes(cb: CallbackQuery, state: FSMContext):
    data = await state.get_data(); await state.clear()
    u = await _user(cb); s = get_settings()
    if not data.get("url") or not data.get("scheduled_at"):
        await cb.message.answer(t(u.language, "session_expired")); await cb.answer(); return
    when = datetime.fromisoformat(data["scheduled_at"])
    async with session_maker()() as session:
        sm = await repo.create_schedule(session, u, data["platform"], data["url"], when, True,
                                        f"{platform_label(data['platform'])} meeting")
        await repo.audit(session, cb.from_user.id, "schedule_create", f"schedule={sm.id}")
        await session.commit(); sid = sm.id
    await cb.message.answer(t(u.language, "schedule_saved", id=sid, when=format_local(when, s.timezone)))
    await cb.answer()

async def _send_schedules(target, user):
    s = get_settings()
    async with session_maker()() as session:
        schedules = await repo.list_schedules(session, user.id)
    if not schedules:
        await target.answer(t(user.language, "no_schedules")); return
    for sm in schedules:
        await target.answer(f"🗓 #{sm.id} {sm.title} — {platform_label(sm.platform)}\n"
                            f"{format_local(sm.scheduled_at, s.timezone)} ({s.timezone})",
                            reply_markup=schedule_actions(sm.id, user.language))

@router.message(Command("schedules"))
async def schedules_cmd(msg: Message):
    await _send_schedules(msg, await _user(msg))

@router.callback_query(F.data.startswith("schedule_cancel:"))
async def schedule_cancel_cb(cb: CallbackQuery):
    sid = int(cb.data.split(":")[1]); u = await _user(cb)
    async with session_maker()() as session:
        ok = await repo.cancel_schedule(session, sid, u.id); await session.commit()
    await cb.message.answer(t(u.language, "schedule_cancelled", id=sid) if ok else t(u.language, "not_found"))
    await cb.answer()

# --- v1.1: smart Q&A ---
async def _do_ask(msg: Message, user, question: str):
    s = get_settings()
    if not s.resolved_ai_provider:
        await msg.answer(t(user.language, "ai_not_configured")); return
    await msg.answer(t(user.language, "ask_searching"))
    async with session_maker()() as session:
        meetings = await repo.qa_meetings(session, user.id)
    if not meetings:
        await msg.answer(t(user.language, "ask_no_data")); return
    excerpts = select_excerpts(meetings, question)
    try:
        answer = await answer_question(s, question, excerpts, user.language)
    except AIError as e:
        await msg.answer(f"❌ {e}"); return
    for i in range(0, len(answer), 4000):
        await msg.answer(answer[i:i+4000])

@router.message(Command("ask"))
async def ask_cmd(msg: Message, state: FSMContext):
    u = await _user(msg)
    if _denied(msg.from_user.id): await msg.answer(t(u.language, "denied")); return
    parts = (msg.text or "").split(maxsplit=1)
    if len(parts) > 1 and parts[1].strip():
        await _do_ask(msg, u, parts[1].strip()); return
    await state.set_state(Ask.waiting_question)
    await msg.answer(t(u.language, "ask_prompt"))

@router.message(Ask.waiting_question)
async def ask_got_question(msg: Message, state: FSMContext):
    await state.clear()
    await _do_ask(msg, await _user(msg), msg.text or "")

@router.message(Command("mystatus"))
async def mystatus(msg: Message):
    u = await _user(msg)
    async with session_maker()() as session:
        meetings = await repo.list_meetings(session, u.id, 10)
    active = [m for m in meetings if m.status in ("created","joining","in_call","recording","processing")]
    if not active: await msg.answer(t(u.language, "no_active")); return
    for m in active:
        await msg.answer(f"#{m.id} {m.title} — {platform_label(m.platform)} — {m.status}",
                         reply_markup=meeting_actions(m.id, active=True, lang=u.language))

async def _send_meetings(target, user, query=""):
    async with session_maker()() as session:
        meetings = await repo.list_meetings(session, user.id, 20, query)
    if not meetings: await target.answer(t(user.language, "no_meetings")); return
    for m in meetings[:10]:
        await target.answer(f"#{m.id} {m.title}\n{platform_label(m.platform)} • {m.status} • {m.created_at:%Y-%m-%d %H:%M}",
                            reply_markup=meeting_actions(m.id, active=m.status in ("joining","in_call","recording"), lang=user.language))

@router.message(Command("meetings"))
async def meetings_cmd(msg: Message): await _send_meetings(msg, await _user(msg))

@router.message(Command("history"))
async def history_cmd(msg: Message, state: FSMContext):
    u = await _user(msg)
    parts = (msg.text or "").split(maxsplit=1)
    if len(parts) > 1: await _send_meetings(msg, u, parts[1]); return
    await state.set_state(Search.waiting_query); await msg.answer(t(u.language, "search_prompt"))

@router.message(Search.waiting_query)
async def history_search(msg: Message, state: FSMContext):
    await state.clear(); await _send_meetings(msg, await _user(msg), msg.text or "")

@router.message(Command("language"))
async def language_cmd(msg: Message):
    u = await _user(msg)
    await msg.answer(t(u.language, "choose_language"), reply_markup=language_keyboard())

@router.callback_query(F.data.startswith("lang:"))
async def set_language(cb: CallbackQuery):
    code = cb.data.split(":", 1)[1]
    async with session_maker()() as session:
        user = await repo.get_user_by_telegram(session, cb.from_user.id)
        if user is None:
            user = await repo.get_or_create_user(session, cb.from_user, code)
        user.language = code; await session.commit()
    await cb.message.answer(t(code, "language_set", language=language_name(code)),
                            reply_markup=main_menu(get_settings().is_admin(cb.from_user.id), code))
    await cb.answer()

@router.message(Command("settings"))
async def settings_cmd(msg: Message):
    u = await _user(msg)
    await msg.answer(t(u.language, "settings_title", language=language_name(u.language),
                       minutes=u.summary_interval_minutes, days=u.retention_days),
                     reply_markup=settings_keyboard(u.language))

@router.callback_query(F.data.startswith("interval:"))
async def set_interval(cb: CallbackQuery):
    v = int(cb.data.split(":")[1]); u = await _user(cb)
    async with session_maker()() as session:
        user = await repo.get_user_by_telegram(session, cb.from_user.id)
        user.summary_interval_minutes = v; await session.commit()
    await cb.message.answer(t(u.language, "interval_set", minutes=v)); await cb.answer()

@router.callback_query(F.data.startswith("retention:"))
async def set_retention(cb: CallbackQuery):
    v = int(cb.data.split(":")[1]); u = await _user(cb)
    async with session_maker()() as session:
        user = await repo.get_user_by_telegram(session, cb.from_user.id)
        user.retention_days = v; await session.commit()
    await cb.message.answer(t(u.language, "retention_set", days=v)); await cb.answer()

@router.message(Command("export"))
async def export_cmd(msg: Message):
    u = await _user(msg)
    async with session_maker()() as session:
        meetings = await repo.list_meetings(session, u.id, 1)
    if not meetings: await msg.answer(t(u.language, "no_export")); return
    await msg.answer(t(u.language, "export_prompt", id=meetings[0].id),
                     reply_markup=meeting_actions(meetings[0].id, lang=u.language))

@router.callback_query(F.data.startswith("export:"))
async def export_cb(cb: CallbackQuery):
    _, fmt, mid = cb.data.split(":"); u = await _user(cb)
    async with session_maker()() as session:
        m = await repo.get_meeting(session, int(mid), u.id)
        if not m: await cb.answer(t(u.language, "not_found"), show_alert=True); return
        summary = m.summaries[-1] if m.summaries else None
        data = {"pdf": export_pdf, "docx": export_docx, "txt": export_txt}[fmt](m, summary)
    await cb.message.answer_document(BufferedInputFile(data, filename=f"meeting-{mid}-report.{fmt}"),
                                     caption=f"Meeting #{mid} report")
    await cb.answer()

@router.callback_query(F.data.startswith("report:"))
async def report_cb(cb: CallbackQuery):
    mid = int(cb.data.split(":")[1]); u = await _user(cb)
    async with session_maker()() as session:
        m = await repo.get_meeting(session, mid, u.id)
        if not m: await cb.answer(t(u.language, "not_found"), show_alert=True); return
        text = build_report_text(m, m.summaries[-1] if m.summaries else None)
    for i in range(0, len(text), 4000): await cb.message.answer(text[i:i+4000])
    await cb.answer()

@router.callback_query(F.data.startswith("transcript:"))
async def transcript_cb(cb: CallbackQuery):
    mid = int(cb.data.split(":")[1]); u = await _user(cb)
    async with session_maker()() as session:
        m = await repo.get_meeting(session, mid, u.id)
        if not m: await cb.answer(t(u.language, "not_found"), show_alert=True); return
        text = format_transcript(m.segments) or t(u.language, "no_transcript")
    for i in range(0, len(text), 4000): await cb.message.answer(text[i:i+4000])
    await cb.answer()

@router.callback_query(F.data.startswith("translate:"))
async def translate_cb(cb: CallbackQuery):
    mid = int(cb.data.split(":")[1]); u = await _user(cb); s = get_settings()
    async with session_maker()() as session:
        m = await repo.get_meeting(session, mid, u.id)
        if not m: await cb.answer(t(u.language, "not_found"), show_alert=True); return
        text = build_report_text(m, m.summaries[-1] if m.summaries else None)
    await cb.answer(t(u.language, "translating"))
    try:
        out = await translate_with_provider(s, text, u.language)
    except AIError as e:
        await cb.message.answer(f"❌ {e}"); return
    for i in range(0, len(out), 4000): await cb.message.answer(out[i:i+4000])

@router.callback_query(F.data.startswith("delete:"))
async def delete_cb(cb: CallbackQuery):
    mid = int(cb.data.split(":")[1]); u = await _user(cb)
    async with session_maker()() as session:
        ok = await repo.delete_meeting(session, mid, u.id)
        await repo.audit(session, cb.from_user.id, "meeting_delete", f"meeting={mid}")
        await session.commit()
    await cb.message.answer(t(u.language, "deleted", id=mid) if ok else t(u.language, "not_found"))
    await cb.answer()

@router.callback_query(F.data.startswith("leave:"))
async def leave_cb(cb: CallbackQuery):
    mid = int(cb.data.split(":")[1]); u = await _user(cb)
    async with session_maker()() as session:
        m = await repo.get_meeting(session, mid, u.id)
        if not m: await cb.answer(t(u.language, "not_found"), show_alert=True); return
        bot_id = m.provider_bot_id; m.status = "cancelled"; await session.commit()
    if bot_id:
        try: await get_provider().leave_bot(bot_id)
        except MeetingProviderError as e: await cb.message.answer(f"⚠️ {e}")
    await cb.message.answer(t(u.language, "left", id=mid)); await cb.answer()

@router.message(F.audio | F.voice | F.document)
async def audio_upload(msg: Message, bot: Bot):
    u = await _user(msg)
    if _denied(msg.from_user.id): await msg.answer(t(u.language, "denied")); return
    s = get_settings()
    file_obj = msg.audio or msg.voice or msg.document
    name = getattr(file_obj, "file_name", None) or "audio.ogg"
    if msg.document and not (msg.document.mime_type or "").startswith("audio"):
        await msg.answer(t(u.language, "audio_only")); return
    if (file_obj.file_size or 0) > s.max_audio_mb * 1024 * 1024:
        await msg.answer(t(u.language, "file_too_large", mb=s.max_audio_mb)); return
    await msg.answer(t(u.language, "transcribing"))
    try:
        tg_file = await bot.get_file(file_obj.file_id)
        buf = await bot.download_file(tg_file.file_path); data = buf.read()
        result = await transcribe_with_provider(s, name, data, "")
    except TranscriptionError as e:
        await msg.answer(f"❌ {e}"); return
    except Exception as e:
        log.exception("audio upload"); await msg.answer(f"❌ {e}"); return
    async with session_maker()() as session:
        m = await repo.create_meeting(session, u, "upload", "", f"Audio: {name}", True, u.language)
        m.status = "processing"; m.detected_language = result["language"]
        for seg in result["segments"]:
            await repo.add_segment(session, m.id, seg["speaker"], seg["text"], seg["start"], seg["end"], result["language"])
        await session.commit(); mid = m.id
    await finalize_meeting(mid)
    await msg.answer(t(u.language, "audio_done", id=mid), reply_markup=meeting_actions(mid, lang=u.language))

@router.message(Command("admin"))
async def admin_cmd(msg: Message):
    u = await _user(msg)
    if not get_settings().is_admin(msg.from_user.id):
        await msg.answer(t(u.language, "admin_only")); return
    await msg.answer(t(u.language, "admin_title"), reply_markup=admin_keyboard(u.language))

@router.callback_query(F.data.startswith("admin"))
async def admin_cb(cb: CallbackQuery):
    u = await _user(cb)
    if not get_settings().is_admin(cb.from_user.id):
        await cb.answer(t(u.language, "admin_only"), show_alert=True); return
    if cb.data == "admin_stats":
        async with session_maker()() as session: st = await repo.stats(session)
        await cb.message.answer(f"📊 Users: {st['users']}\nMeetings: {st['meetings']}\nActive: {st['active']}\nTranscript segments: {st['segments']}")
    elif cb.data == "admin_users":
        async with session_maker()() as session: users = await repo.recent_users(session)
        await cb.message.answer("\n".join(f"• {x.first_name} @{x.username} id={x.telegram_id} lang={x.language}" for x in users) or "No users")
    elif cb.data == "admin_config":
        st = get_settings().config_status()
        await cb.message.answer("🔧 Config (values hidden)\n" + "\n".join(
            f"{'✅' if v else '❌'} {k}: {v if isinstance(v, str) else ('set' if v else 'NOT SET')}" for k, v in st.items()))
    await cb.answer()

@router.callback_query(F.data.in_({"menu","help","newmeeting","upload","schedule","ask","mystatus","meetings","settings","language","admin"}))
async def menu_cb(cb: CallbackQuery, state: FSMContext):
    s = get_settings(); u = await _user(cb); lang = u.language
    if cb.data == "menu":
        await cb.message.answer(t(lang, "main_menu"), reply_markup=main_menu(s.is_admin(cb.from_user.id), lang))
    elif cb.data == "help":
        await cb.message.answer(t(lang, "help"))
    elif cb.data == "newmeeting":
        await state.set_state(NewMeeting.waiting_url); await cb.message.answer(t(lang, "send_link"))
    elif cb.data == "schedule":
        await state.set_state(ScheduleMeeting.waiting_url); await cb.message.answer(t(lang, "schedule_send_link"))
    elif cb.data == "ask":
        await state.set_state(Ask.waiting_question); await cb.message.answer(t(lang, "ask_prompt"))
    elif cb.data == "upload":
        await cb.message.answer(t(lang, "send_audio_now"))
    elif cb.data == "mystatus":
        async with session_maker()() as session:
            meetings = await repo.list_meetings(session, u.id, 10)
        active = [m for m in meetings if m.status in ("created","joining","in_call","recording","processing")]
        if not active: await cb.message.answer(t(lang, "no_active"))
        for m in active:
            await cb.message.answer(f"#{m.id} {m.title} — {platform_label(m.platform)} — {m.status}",
                                    reply_markup=meeting_actions(m.id, active=True, lang=lang))
    elif cb.data == "meetings":
        await _send_meetings(cb.message, u)
    elif cb.data == "settings":
        await cb.message.answer(t(lang, "settings_title", language=language_name(lang),
                                  minutes=u.summary_interval_minutes, days=u.retention_days),
                                reply_markup=settings_keyboard(lang))
    elif cb.data == "language":
        await cb.message.answer(t(lang, "choose_language"), reply_markup=language_keyboard())
    elif cb.data == "admin":
        if s.is_admin(cb.from_user.id):
            await cb.message.answer(t(lang, "admin_title"), reply_markup=admin_keyboard(lang))
        else:
            await cb.answer(t(lang, "admin_only"), show_alert=True); return
    await cb.answer()
