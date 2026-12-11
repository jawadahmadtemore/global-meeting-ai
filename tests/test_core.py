import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pytest
from app.core.url_validation import validate_meeting_url
from app.core.config import Settings
from app.services.ai.analysis import parse_analysis_json, format_transcript, format_timestamp
from app.services.meeting.recall import parse_webhook, parse_transcript_payload, map_recall_status, RecallProvider
from app.services.meeting.base import MeetingNotConfigured
from app.bot.keyboards.menus import main_menu, consent_keyboard, language_keyboard, meeting_actions

def test_zoom(): assert validate_meeting_url("https://zoom.us/j/123456789?pwd=abc")[0] == "zoom"
def test_zoom_subdomain(): assert validate_meeting_url("https://us02web.zoom.us/j/123")[0] == "zoom"
def test_meet(): assert validate_meeting_url("https://meet.google.com/abc-defg-hij")[0] == "google_meet"
def test_teams(): assert validate_meeting_url("https://teams.microsoft.com/l/meetup-join/19%3ameeting_x")[0] == "microsoft_teams"
def test_invalid(): assert validate_meeting_url("https://example.com/j/1")[0] is None
def test_http_rejected(): assert validate_meeting_url("http://zoom.us/j/1")[0] is None
def test_missing_path(): assert validate_meeting_url("https://zoom.us/")[0] is None
def test_config_admin_allow():
    s = Settings(admin_telegram_ids="1,2", allowed_telegram_ids="3", database_url="postgres://u:p@h/db")
    assert s.is_admin(1) and s.is_allowed(3) and s.is_allowed(1) and not s.is_allowed(9)
    assert s.database_url.startswith("postgresql+asyncpg://")
def test_config_open_when_no_allowlist(): assert Settings().is_allowed(12345)
def test_parse_json():
    d = parse_analysis_json('```json\n{"summary":"S","decisions":["D"],"tasks":[{"task":"T","owner":"A","deadline":"Fri"}],"questions":["Q"],"key_points":["K"]}\n```')
    assert d["summary"]=="S" and d["tasks"][0]["owner"]=="A" and d["decisions"]==["D"]
def test_parse_fallback(): assert parse_analysis_json("plain summary")["summary"]=="plain summary"
def test_transcript_format():
    out = format_transcript([{"speaker":"Ali","text":"Hello","start":65}])
    assert out == "[01:05] Ali: Hello" and format_timestamp(3661)=="01:01:01"
def test_webhook_transcript():
    p = parse_webhook({"event":"transcript.data","data":{"bot":{"id":"b1"},"data":{"participant":{"name":"Sara"},"words":[{"text":"Hello"},{"text":"world","start_timestamp":{"relative":2}}]}}})
    assert p["bot_id"]=="b1" and p["segments"][0]["speaker"]=="Sara" and "Hello" in p["segments"][0]["text"]
def test_webhook_status():
    p = parse_webhook({"event":"bot.status_change","data":{"bot":{"id":"b2"},"status":{"code":"in_call_recording"}}})
    assert p["status"]=="recording"
def test_transcript_payload():
    segs = parse_transcript_payload([{"speaker":"A","words":[{"text":"Hi","start_timestamp":{"relative":1},"end_timestamp":{"relative":2}}]}])
    assert segs[0]["text"]=="Hi" and segs[0]["start"]==1.0
def test_status_map(): assert map_recall_status({"status_changes":[{"code":"done"}]})=="done"
@pytest.mark.asyncio
async def test_recall_not_configured():
    with pytest.raises(MeetingNotConfigured):
        await RecallProvider("", "https://us-east-1.recall.ai/api/v1").create_bot("https://zoom.us/j/1","bot")
def test_keyboards():
    assert main_menu(True).inline_keyboard and consent_keyboard().inline_keyboard
    assert language_keyboard().inline_keyboard and meeting_actions(1, active=True).inline_keyboard
