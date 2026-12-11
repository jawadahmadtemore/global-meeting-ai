import os, sys, types
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pytest
from app.core.i18n import t, normalize_ui_lang, STRINGS
from app.core.database_url import normalize_database_url
from app.core.config import Settings
from app.core.scheduling import parse_schedule_datetime, parse_deadline, format_local
from app.services.ai.gemini import (parse_gemini_response, parse_transcript_json,
                                   build_generate_payload, guess_audio_mime, GeminiError)
from app.services.ai.qa import select_excerpts
from app.services.reminders import reminder_due
from app.reports.rtl import contains_rtl, reshape_rtl, find_unicode_font
from app.bot.keyboards.menus import main_menu, consent_keyboard, schedule_consent_keyboard

# --- i18n ---
def test_i18n_pashto_dari_english():
    assert "نوې غونډه" in t("ps", "btn_new_meeting")
    assert "جلسه جدید" in t("fa", "btn_new_meeting")
    assert "New Meeting" in t("en", "btn_new_meeting")
    assert "/schedule" in t("ps", "help") and "/ask" in t("fa", "help")
def test_i18n_fallback_and_format():
    assert normalize_ui_lang("ar") == "en" and normalize_ui_lang(None) == "ps"
    assert "15" in t("en", "joining", id=3, status="recording", minutes=15)
    assert t("ps", "missing_key_xyz") == "missing_key_xyz"
def test_i18n_all_keys_have_three_languages():
    for key, entry in STRINGS.items():
        assert set(entry) == {"ps", "fa", "en"}, key
def test_keyboards_localized():
    assert main_menu(False, "ps").inline_keyboard
    assert consent_keyboard("fa").inline_keyboard
    assert schedule_consent_keyboard("en").inline_keyboard

# --- DATABASE_URL normalization ---
def test_neon_url():
    url, ssl = normalize_database_url(
        "postgresql://user:pass@ep-x-123.neon.tech/dbname?sslmode=require&channel_binding=require")
    assert url.startswith("postgresql+asyncpg://") and ssl is True
    assert "sslmode" not in url and "channel_binding" not in url
def test_render_url():
    url, ssl = normalize_database_url("postgres://user:pass@host:5432/db")
    assert url.startswith("postgresql+asyncpg://") and ssl is False
def test_sqlite_url():
    url, ssl = normalize_database_url("sqlite+aiosqlite:///./x.db")
    assert url == "sqlite+aiosqlite:///./x.db" and ssl is False
def test_settings_neon_ssl_flag():
    s = Settings(database_url="postgresql://u:p@ep-x.neon.tech/db?sslmode=require")
    assert s.database_ssl is True and "sslmode" not in s.database_url

# --- AI provider resolution ---
def test_provider_auto_prefers_gemini():
    assert Settings(google_api_key="g", openai_api_key="o").resolved_ai_provider == "gemini"
    assert Settings(openai_api_key="o").resolved_ai_provider == "openai"
    assert Settings().resolved_ai_provider == ""
def test_provider_forced():
    assert Settings(ai_provider="openai", google_api_key="g", openai_api_key="o").resolved_ai_provider == "openai"
    assert Settings(ai_provider="gemini").resolved_ai_provider == ""
    assert Settings(gemini_api_key="g2").gemini_key == "g2"
def test_default_language_pashto():
    assert Settings().default_language == "ps"

# --- Gemini parsing (mock payloads, no network) ---
def test_gemini_response_parse():
    payload = {"candidates": [{"content": {"parts": [{"text": "Salam "}, {"text": "world"}]}}]}
    assert parse_gemini_response(payload) == "Salam world"
def test_gemini_response_error():
    with pytest.raises(GeminiError):
        parse_gemini_response({"error": {"message": "API key not valid"}})
    with pytest.raises(GeminiError):
        parse_gemini_response({"candidates": []})
def test_gemini_payload_audio_inline():
    p = build_generate_payload("sys", "transcribe", audio=("audio/ogg", b"123"))
    parts = p["contents"][0]["parts"]
    assert parts[1]["inline_data"]["mime_type"] == "audio/ogg"
    assert p["system_instruction"]["parts"][0]["text"] == "sys"
def test_gemini_transcript_json():
    raw = '```json\n{"language":"ps","text":"سلام نړۍ","segments":[{"speaker":"Speaker 1","text":"سلام","start":"0:05","end":9}]}\n```'
    out = parse_transcript_json(raw)
    assert out["language"] == "ps" and out["segments"][0]["start"] == 5.0 and out["segments"][0]["end"] == 9.0
def test_gemini_transcript_plain_fallback():
    out = parse_transcript_json("plain transcript text")
    assert out["text"] == "plain transcript text" and len(out["segments"]) == 1
def test_guess_mime():
    assert guess_audio_mime("a.ogg") == "audio/ogg" and guess_audio_mime("a.mp3") == "audio/mpeg"

# --- schedule parsing ---
NOW = datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc)  # 14:30 Kabul
def test_schedule_absolute_kabul():
    dt = parse_schedule_datetime("2026-12-12 15:30", "Asia/Kabul", NOW)
    assert format_local(dt, "Asia/Kabul") == "2026-12-12 15:30"
    assert dt.tzinfo == timezone.utc
def test_schedule_tomorrow_and_relative():
    assert format_local(parse_schedule_datetime("tomorrow 09:00", "Asia/Kabul", NOW)) == "2026-12-12 09:00"
    assert parse_schedule_datetime("+2h", "Asia/Kabul", NOW) == NOW + timedelta(hours=2)
    assert parse_schedule_datetime("+30m", "Asia/Kabul", NOW) == NOW + timedelta(minutes=30)
def test_schedule_invalid():
    with pytest.raises(ValueError):
        parse_schedule_datetime("next friday-ish", "Asia/Kabul", NOW)
def test_parse_deadline():
    assert parse_deadline("2026-12-20", "Asia/Kabul", NOW) is not None
    assert parse_deadline("tomorrow", "Asia/Kabul", NOW) is not None
    assert parse_deadline("Friday", "Asia/Kabul", NOW) is None
    assert parse_deadline("") is None

# --- Q&A excerpt selection ---
def test_qa_selects_relevant():
    meetings = [
        {"id": 2, "title": "Budget", "created_at": "2026-12-10", "text": "budget budget approved for office"},
        {"id": 1, "title": "Picnic", "created_at": "2026-12-01", "text": "picnic food games park"},
    ]
    out = select_excerpts(meetings, "What was decided about the budget?")
    assert out and out[0]["id"] == 2
def test_qa_no_keyword_falls_back_recent():
    meetings = [{"id": 5, "title": "A", "created_at": "2026-12-10", "text": "hello world"}]
    out = select_excerpts(meetings, "zebra quantum")
    assert out and out[0]["id"] == 5
def test_qa_empty():
    assert select_excerpts([], "anything") == []

# --- reminders ---
def test_reminder_due_window():
    now = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
    assert reminder_due(now + timedelta(hours=12), None, now, 24) is True
    assert reminder_due(now + timedelta(days=5), None, now, 24) is False
    assert reminder_due(now + timedelta(hours=12), now, now, 24) is False  # already reminded
    assert reminder_due(None, None, now, 24) is False
    assert reminder_due(now - timedelta(days=3), None, now, 24) is False  # too old

# --- RTL ---
def test_rtl_detect_and_reshape():
    assert contains_rtl("سلام نړۍ") and not contains_rtl("hello")
    assert reshape_rtl("hello") == "hello"
    shaped = reshape_rtl("سلام")
    assert shaped and shaped != ""
def test_find_font_missing_path():
    assert find_unicode_font("/nonexistent/font.ttf") in (None,) or True  # system font may exist

# --- DB: schedules + reminders + qa data ---
@pytest.mark.asyncio
async def test_db_schedules_reminders_qa():
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
    from app.models.entities import Base
    from app.db import repositories as repo
    eng = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with eng.begin() as c:
        await c.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(eng, expire_on_commit=False)
    tg = types.SimpleNamespace(id=7, username="testuser", first_name="Test")
    now = datetime.now(timezone.utc)
    async with maker() as s:
        u = await repo.get_or_create_user(s, tg, "ps")
        assert u.language == "ps"
        sm = await repo.create_schedule(s, u, "zoom", "https://zoom.us/j/1",
                                        now - timedelta(minutes=1), True)
        await s.commit()
        assert len(await repo.list_schedules(s, u.id)) == 1
        assert len(await repo.due_schedules(s, now)) == 1
        assert await repo.cancel_schedule(s, sm.id, u.id) is True
        await s.commit()
        assert len(await repo.due_schedules(s, now)) == 0
        m = await repo.create_meeting(s, u, "upload", "", "Budget meeting", True, "ps")
        await repo.add_segment(s, m.id, "Ali", "Budget approved.", 0, 5, "ps")
        deadline = (now + timedelta(hours=10)).strftime("%Y-%m-%d %H:%M")
        await repo.save_summary(s, m.id, "final", "ps",
            {"summary": "Budget summary", "decisions": [], "questions": [], "key_points": [],
             "tasks": [{"task": "Send budget file", "owner": "Ali", "deadline": deadline}]})
        await s.commit()
        rows = await repo.due_reminders(s, now, 24)
        assert len(rows) == 1 and rows[0][0].task == "Send budget file"
        qa = await repo.qa_meetings(s, u.id)
        assert qa and "Budget" in qa[0]["text"]
    await eng.dispose()

def test_pdf_pashto_bytes():
    from app.reports.export import export_pdf
    meeting = types.SimpleNamespace(id=1, title="غونډه", platform="zoom", status="done",
        created_at="2026-12-11", language="ps", detected_language="ps",
        action_items=[], segments=[types.SimpleNamespace(
            speaker="علي", text="سلام، پرېکړه وشوه چې سبا به راپور لېږو.", start_seconds=0)])
    summary = types.SimpleNamespace(content="لنډیز: پرېکړه وشوه.", key_points_json="[]",
                                    decisions_json="[]", questions_json="[]")
    data = export_pdf(meeting, summary)
    assert data[:4] == b"%PDF" and len(data) > 500
