import logging
from aiogram import Router, F, Bot
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, BufferedInputFile
from app.core.config import get_settings
from app.core.url_validation import validate_meeting_url, platform_label
from app.core.languages import language_name
from app.db.session import session_maker
from app.db import repositories as repo
from app.bot.keyboards.menus import main_menu, consent_keyboard, language_keyboard, meeting_actions, settings_keyboard, admin_keyboard
from app.services.meeting.base import MeetingNotConfigured, MeetingProviderError
from app.services.orchestrator import get_provider, finalize_meeting
from app.services.transcription.openai_transcribe import transcribe_audio, TranscriptionError
from app.services.ai.analysis import format_transcript, translate_text, AIError
from app.reports.export import export_pdf, export_docx, export_txt, build_report_text

log = logging.getLogger(__name__)
router = Router()

class NewMeeting(StatesGroup):
    waiting_url = State(); waiting_consent = State()
class Search(StatesGroup):
    waiting_query = State()
class Broadcast(StatesGroup):
    waiting_text = State()

HELP = """🌍 GLOBAL MEETING AI
Send a Zoom / Google Meet / Teams link and (with everyone's consent) the meeting agent joins, transcribes in Pashto, Dari, English, Arabic, Urdu & more, sends live notes, and gives a final report.

Commands:
/newmeeting — join a meeting by link
/mystatus — your active meetings
/meetings — history & exports
/history — search history
/settings — language, summary interval, retention
/language — report language
/export — export latest meeting
/cancel — cancel current action / leave
/admin — admin panel (admins only)

No live-meeting provider configured? Send an audio/voice file and it will be transcribed into a report."""

async def _user(message_or_cb):
    s = get_settings(); tg = message_or_cb.from_user
    async with session_maker()() as session:
        u = await repo.get_or_create_user(session, tg, s.default_language, s.summary_interval_minutes, s.retention_days)
        await session.commit(); await session.refresh(u); return u

def _denied(uid): return not get_settings().is_allowed(uid)

@router.message(CommandStart())
async def start(msg: Message):
    if _denied(msg.from_user.id): await msg.answer("⛔ You are not on the allowlist. Contact the admin."); return
    u = await _user(msg); s = get_settings()
    note = "" if s.recall_api_key else "\n\n⚠️ Live meeting joining is NOT configured yet (RECALL_API_KEY missing). You can still send an audio file for transcription."
    await msg.answer(f"Assalamu alaikum {msg.from_user.first_name or ''}! 🌍\nWelcome to GLOBAL MEETING AI.\nLanguage: {language_name(u.language)}{note}\n\n{HELP}",
                     reply_markup=main_menu(s.is_admin(msg.from_user.id)))

@router.message(Command("help"))
async def help_cmd(msg: Message): await msg.answer(HELP, reply_markup=main_menu(get_settings().is_admin(msg.from_user.id)))

@router.message(Command("cancel"))
async def cancel(msg: Message, state: FSMContext):
    await state.clear(); await msg.answer("Cancelled. Use /mystatus to leave an active meeting.", reply_markup=main_menu(get_settings().is_admin(msg.from_user.id)))

@router.message(Command("newmeeting"))
async def newmeeting(msg: Message, state: FSMContext):
    if _denied(msg.from_user.id): await msg.answer("⛔ Not allowed."); return
    await state.set_state(NewMeeting.waiting_url)
    await msg.answer("🎥 Send the full meeting link (Zoom / Google Meet / Microsoft Teams):")

@router.message(NewMeeting.waiting_url)
async def got_url(msg: Message, state: FSMContext):
    platform, result = validate_meeting_url(msg.text or "")
    if not platform:
        await msg.answer(f"❌ {result}\nSend a valid link or /cancel."); return
    await state.update_data(platform=platform, url=result)
    await state.set_state(NewMeeting.waiting_consent)
    await msg.answer(f"✅ {platform_label(platform)} link accepted.\n\n⚠️ CONSENT REQUIRED\nThe agent will join visibly, record and transcribe. You must confirm every participant consents, and follow your platform/organization policy and local law.",
                     reply_markup=consent_keyboard())

@router.callback_query(F.data == "consent_no")
async def consent_no(cb: CallbackQuery, state: FSMContext):
    await state.clear(); await cb.message.answer("Cancelled — no meeting joined."); await cb.answer()

@router.callback_query(F.data == "consent_yes")
async def consent_yes(cb: CallbackQuery, state: FSMContext):
    data = await state.get_data(); await state.clear()
    if not data.get("url"): await cb.message.answer("Session expired. Use /newmeeting again."); await cb.answer(); return
    s = get_settings(); u = await _user(cb)
    async with session_maker()() as session:
        m = await repo.create_meeting(session, u, data["platform"], data["url"], f"{platform_label(data['platform'])} meeting", True, u.language)
        await repo.audit(session, cb.from_user.id, "meeting_create", f"meeting={m.id} platform={data['platform']}")
        await session.commit(); mid = m.id
    webhook = f"{s.public_base_url.rstrip('/')}/webhooks/recall" if s.public_base_url else ""
    try:
        bot = await get_provider().create_bot(data["url"], s.bot_name_in_meeting, webhook)
    except MeetingNotConfigured as e:
        async with session_maker()() as session:
            m = await repo.get_meeting(session, mid); m.status = "failed"; m.error_message = str(e); await session.commit()
        await cb.message.answer(f"⚠️ {e}\n\nYour meeting record #{mid} was saved but NO agent joined. Alternative: send an audio/voice file here and I will transcribe it into a report.")
        await cb.answer(); return
    except MeetingProviderError as e:
        async with session_maker()() as session:
            m = await repo.get_meeting(session, mid); m.status = "failed"; m.error_message = str(e); await session.commit()
        await cb.message.answer(f"❌ Could not join the meeting.\n{e}\nCheck the link, waiting-room/admission settings, and provider account.")
        await cb.answer(); return
    async with session_maker()() as session:
        m = await repo.get_meeting(session, mid); m.provider = "recall"; m.provider_bot_id = bot.id; m.status = bot.status; await session.commit()
    await cb.message.answer(f"🤖 Meeting agent is joining (meeting #{mid}, status: {bot.status}).\nAdmit it from the waiting room if asked. Live notes every {u.summary_interval_minutes} min. Use /mystatus.",
                            reply_markup=meeting_actions(mid, active=True))
    await cb.answer()

@router.message(Command("mystatus"))
async def mystatus(msg: Message):
    u = await _user(msg)
    async with session_maker()() as session:
        meetings = await repo.list_meetings(session, u.id, 10)
    active = [m for m in meetings if m.status in ("created","joining","in_call","recording","processing")]
    if not active: await msg.answer("No active meeting. Use /newmeeting."); return
    for m in active:
        await msg.answer(f"#{m.id} {m.title} — {platform_label(m.platform)} — status: {m.status}", reply_markup=meeting_actions(m.id, active=True))

async def _send_meetings(target, user, query=""):
    async with session_maker()() as session:
        meetings = await repo.list_meetings(session, user.id, 20, query)
    if not meetings: await target.answer("No meetings found. Use /newmeeting or send an audio file."); return
    for m in meetings[:10]:
        await target.answer(f"#{m.id} {m.title}\n{platform_label(m.platform)} • {m.status} • {m.created_at:%Y-%m-%d %H:%M}",
                            reply_markup=meeting_actions(m.id, active=m.status in ("joining","in_call","recording")))

@router.message(Command("meetings"))
async def meetings_cmd(msg: Message): await _send_meetings(msg, await _user(msg))

@router.message(Command("history"))
async def history_cmd(msg: Message, state: FSMContext):
    parts = (msg.text or "").split(maxsplit=1)
    if len(parts) > 1: await _send_meetings(msg, await _user(msg), parts[1]); return
    await state.set_state(Search.waiting_query); await msg.answer("🔎 Send a search word (title/platform/status), or /meetings for all:")

@router.message(Search.waiting_query)
async def history_search(msg: Message, state: FSMContext):
    await state.clear(); await _send_meetings(msg, await _user(msg), msg.text or "")

@router.message(Command("language"))
async def language_cmd(msg: Message): await msg.answer("🌐 Choose report language:", reply_markup=language_keyboard())

@router.callback_query(F.data.startswith("lang:"))
async def set_language(cb: CallbackQuery):
    code = cb.data.split(":", 1)[1]; u = await _user(cb)
    async with session_maker()() as session:
        user = await repo.get_user_by_telegram(session, cb.from_user.id); user.language = code; await session.commit()
    await cb.message.answer(f"✅ Language set to {language_name(code)}"); await cb.answer()

@router.message(Command("settings"))
async def settings_cmd(msg: Message):
    u = await _user(msg)
    await msg.answer(f"⚙️ Settings\nLanguage: {language_name(u.language)}\nLive summary: every {u.summary_interval_minutes} min\nRetention: {u.retention_days} days",
                     reply_markup=settings_keyboard())

@router.callback_query(F.data.startswith("interval:"))
async def set_interval(cb: CallbackQuery):
    v = int(cb.data.split(":")[1])
    async with session_maker()() as session:
        user = await repo.get_user_by_telegram(session, cb.from_user.id); user.summary_interval_minutes = v; await session.commit()
    await cb.message.answer(f"✅ Live summary every {v} minutes."); await cb.answer()

@router.callback_query(F.data.startswith("retention:"))
async def set_retention(cb: CallbackQuery):
    v = int(cb.data.split(":")[1])
    async with session_maker()() as session:
        user = await repo.get_user_by_telegram(session, cb.from_user.id); user.retention_days = v; await session.commit()
    await cb.message.answer(f"✅ Data retention set to {v} days. Older meetings are auto-deleted."); await cb.answer()

@router.message(Command("export"))
async def export_cmd(msg: Message):
    u = await _user(msg)
    async with session_maker()() as session:
        meetings = await repo.list_meetings(session, u.id, 1)
    if not meetings: await msg.answer("No meeting to export yet."); return
    await msg.answer(f"Export meeting #{meetings[0].id}:", reply_markup=meeting_actions(meetings[0].id))

@router.callback_query(F.data.startswith("export:"))
async def export_cb(cb: CallbackQuery):
    _, fmt, mid = cb.data.split(":"); u = await _user(cb)
    async with session_maker()() as session:
        m = await repo.get_meeting(session, int(mid), u.id)
        if not m: await cb.answer("Not found", show_alert=True); return
        summary = m.summaries[-1] if m.summaries else None
        data = {"pdf": export_pdf, "docx": export_docx, "txt": export_txt}[fmt](m, summary)
    await cb.message.answer_document(BufferedInputFile(data, filename=f"meeting-{mid}-report.{fmt}"), caption=f"Meeting #{mid} report")
    await cb.answer()

@router.callback_query(F.data.startswith("report:"))
async def report_cb(cb: CallbackQuery):
    mid = int(cb.data.split(":")[1]); u = await _user(cb)
    async with session_maker()() as session:
        m = await repo.get_meeting(session, mid, u.id)
        if not m: await cb.answer("Not found", show_alert=True); return
        text = build_report_text(m, m.summaries[-1] if m.summaries else None)
    for i in range(0, len(text), 4000): await cb.message.answer(text[i:i+4000])
    await cb.answer()

@router.callback_query(F.data.startswith("transcript:"))
async def transcript_cb(cb: CallbackQuery):
    mid = int(cb.data.split(":")[1]); u = await _user(cb)
    async with session_maker()() as session:
        m = await repo.get_meeting(session, mid, u.id)
        if not m: await cb.answer("Not found", show_alert=True); return
        text = format_transcript(m.segments) or "No transcript yet."
    for i in range(0, len(text), 4000): await cb.message.answer(text[i:i+4000])
    await cb.answer()

@router.callback_query(F.data.startswith("translate:"))
async def translate_cb(cb: CallbackQuery):
    mid = int(cb.data.split(":")[1]); u = await _user(cb); s = get_settings()
    async with session_maker()() as session:
        m = await repo.get_meeting(session, mid, u.id)
        if not m: await cb.answer("Not found", show_alert=True); return
        text = build_report_text(m, m.summaries[-1] if m.summaries else None)
    await cb.answer("Translating…")
    try:
        out = await translate_text(s.openai_api_key, s.openai_chat_model, text, u.language)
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
    await cb.message.answer(f"🗑 Meeting #{mid} permanently deleted." if ok else "Not found."); await cb.answer()

@router.callback_query(F.data.startswith("leave:"))
async def leave_cb(cb: CallbackQuery):
    mid = int(cb.data.split(":")[1]); u = await _user(cb)
    async with session_maker()() as session:
        m = await repo.get_meeting(session, mid, u.id)
        if not m: await cb.answer("Not found", show_alert=True); return
        bot_id = m.provider_bot_id; m.status = "cancelled"; await session.commit()
    if bot_id:
        try: await get_provider().leave_bot(bot_id)
        except MeetingProviderError as e: await cb.message.answer(f"⚠️ Leave request: {e}")
    await cb.message.answer(f"⏹ Meeting #{mid} cancelled / agent leaving."); await cb.answer()

@router.message(F.audio | F.voice | F.document)
async def audio_upload(msg: Message, bot: Bot):
    if _denied(msg.from_user.id): await msg.answer("⛔ Not allowed."); return
    s = get_settings(); u = await _user(msg)
    file_obj = msg.audio or msg.voice or msg.document
    name = getattr(file_obj, "file_name", None) or "audio.ogg"
    if msg.document and not (msg.document.mime_type or "").startswith("audio"):
        await msg.answer("Send an audio/voice file (mp3, m4a, wav, ogg) or a meeting link via /newmeeting."); return
    if (file_obj.file_size or 0) > s.max_audio_mb * 1024 * 1024:
        await msg.answer(f"❌ File too large (max {s.max_audio_mb} MB)."); return
    await msg.answer("🎙 Transcribing… this can take a minute.")
    try:
        tg_file = await bot.get_file(file_obj.file_id)
        buf = await bot.download_file(tg_file.file_path); data = buf.read()
        result = await transcribe_audio(s.openai_api_key, s.openai_transcribe_model, name, data, "")
    except TranscriptionError as e:
        await msg.answer(f"❌ {e}"); return
    except Exception as e:
        log.exception("audio upload"); await msg.answer(f"❌ Could not process audio: {e}"); return
    async with session_maker()() as session:
        m = await repo.create_meeting(session, u, "upload", "", f"Audio: {name}", True, u.language)
        m.status = "processing"; m.detected_language = result["language"]
        for seg in result["segments"]:
            await repo.add_segment(session, m.id, seg["speaker"], seg["text"], seg["start"], seg["end"], result["language"])
        await session.commit(); mid = m.id
    await finalize_meeting(mid)
    await msg.answer(f"✅ Done. Meeting #{mid}", reply_markup=meeting_actions(mid))

@router.message(Command("admin"))
async def admin_cmd(msg: Message):
    if not get_settings().is_admin(msg.from_user.id): await msg.answer("⛔ Admins only. Set ADMIN_TELEGRAM_IDS in Render env vars."); return
    await msg.answer("🛠 Admin Panel", reply_markup=admin_keyboard())

@router.callback_query(F.data.startswith("admin"))
async def admin_cb(cb: CallbackQuery):
    if not get_settings().is_admin(cb.from_user.id): await cb.answer("Admins only", show_alert=True); return
    if cb.data == "admin_stats":
        async with session_maker()() as session: st = await repo.stats(session)
        await cb.message.answer(f"📊 Users: {st['users']}\nMeetings: {st['meetings']}\nActive: {st['active']}\nTranscript segments: {st['segments']}")
    elif cb.data == "admin_users":
        async with session_maker()() as session: users = await repo.recent_users(session)
        await cb.message.answer("\n".join(f"• {u.first_name} @{u.username} id={u.telegram_id} lang={u.language}" for u in users) or "No users")
    elif cb.data == "admin_config":
        st = get_settings().config_status()
        await cb.message.answer("🔧 Config (values hidden)\n" + "\n".join(f"{'✅' if v else '❌'} {k}: {v if isinstance(v,str) else ('set' if v else 'NOT SET')}" for k, v in st.items()))
    await cb.answer()

@router.callback_query(F.data.in_({"menu","help","newmeeting","upload","mystatus","meetings","settings","language","admin"}))
async def menu_cb(cb: CallbackQuery, state: FSMContext):
    s = get_settings()
    if cb.data == "menu": await cb.message.answer("Main menu", reply_markup=main_menu(s.is_admin(cb.from_user.id)))
    elif cb.data == "help": await cb.message.answer(HELP)
    elif cb.data == "newmeeting":
        await state.set_state(NewMeeting.waiting_url); await cb.message.answer("🎥 Send the full meeting link:")
    elif cb.data == "upload": await cb.message.answer("🎙 Send an audio or voice file now and I will transcribe it.")
    elif cb.data == "mystatus":
        async with session_maker()() as session:
            u = await repo.get_or_create_user(session, cb.from_user, s.default_language, s.summary_interval_minutes, s.retention_days)
            await session.commit()
            meetings = await repo.list_meetings(session, u.id, 10)
        active = [m for m in meetings if m.status in ("created","joining","in_call","recording","processing")]
        if not active: await cb.message.answer("No active meeting. Use /newmeeting.")
        for m in active:
            await cb.message.answer(f"#{m.id} {m.title} — {platform_label(m.platform)} — status: {m.status}", reply_markup=meeting_actions(m.id, active=True))
    elif cb.data == "meetings":
        # Build a light shim: use callback user directly
        async with session_maker()() as session:
            u = await repo.get_or_create_user(session, cb.from_user, s.default_language, s.summary_interval_minutes, s.retention_days)
            await session.commit(); await _send_meetings(cb.message, u)
    elif cb.data == "settings": await cb.message.answer("⚙️ Settings", reply_markup=settings_keyboard())
    elif cb.data == "language": await cb.message.answer("🌐 Choose report language:", reply_markup=language_keyboard())
    elif cb.data == "admin":
        if s.is_admin(cb.from_user.id): await cb.message.answer("🛠 Admin Panel", reply_markup=admin_keyboard())
        else: await cb.answer("Admins only", show_alert=True); return
    await cb.answer()
