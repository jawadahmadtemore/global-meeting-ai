"""v2 bot layer: pagination math, guard pure logic, profile text, i18n keys.

Pure-logic only: no DB, no Telegram, no network. Importing the handlers
module pulls the app config/services import chain but runs nothing.
"""
from datetime import datetime, timezone

from app.core.i18n import STRINGS, t
from app.bot.handlers.main import (
    PAGE_SIZE, paginate, page_math, status_blocks, maintenance_blocks,
    build_profile_text,
)
from app.bot.keyboards.menus import main_menu, pagination_keyboard, meetings_page_keyboard

V2_KEYS = [
    "btn_profile", "profile", "profile_title", "profile_name", "profile_id",
    "profile_language", "profile_plan", "plan", "usage",
    "profile_usage_meetings", "profile_usage_minutes",
    "profile_meetings_count", "profile_member_since", "profile_status",
    "status_active", "status_blocked", "status_deactivated",
    "maintenance", "blocked", "deactivated", "limit_reached",
    "page", "prev", "next", "btn_prev", "btn_next",
    "meetings_title", "history_title", "admin_web_panel",
]


# --- pagination math ---
def test_page_size_is_five():
    assert PAGE_SIZE == 5


def test_paginate_slices_and_clamps():
    items = list(range(12))
    page_items, page, total = paginate(items, 0)
    assert page_items == [0, 1, 2, 3, 4] and page == 0 and total == 3
    page_items, page, total = paginate(items, 2)
    assert page_items == [10, 11] and page == 2 and total == 3
    # out-of-range pages clamp instead of erroring / going empty
    assert paginate(items, 99) == ([10, 11], 2, 3)
    assert paginate(items, -3)[1] == 0
    assert paginate([], 0) == ([], 0, 1)
    assert paginate(list(range(5)), 0) == (list(range(5)), 0, 1)
    assert paginate(list(range(6)), 1) == ([5], 1, 2)


def test_page_math_offsets():
    assert page_math(0, 0) == (0, 1, 0)
    assert page_math(12, 1) == (1, 3, 5)
    assert page_math(12, 99) == (2, 3, 10)
    assert page_math(12, -1) == (0, 3, 0)
    assert page_math(10, 1, size=3) == (1, 4, 3)


def test_pagination_keyboard_callbacks():
    kb = pagination_keyboard("meetings", 1, 3, "en")
    datas = [b.callback_data for row in kb.inline_keyboard for b in row]
    assert datas == ["page:meetings:0", "page:noop", "page:meetings:2"]
    first = [b.callback_data for b in pagination_keyboard("history", 0, 3, "en").inline_keyboard[0]]
    assert first == ["page:noop", "page:history:1"]  # no Prev on first page
    last = [b.callback_data for b in pagination_keyboard("history", 2, 3, "en").inline_keyboard[0]]
    assert last == ["page:history:1", "page:noop"]  # no Next on last page


def test_meetings_page_keyboard_rows():
    class M:  # minimal stand-in
        def __init__(self, i): self.id, self.title = i, f"Meeting {i}"
    kb = meetings_page_keyboard([M(1), M(2)], "meetings", 0, 2, "en")
    datas = [[b.callback_data for b in row] for row in kb.inline_keyboard]
    assert datas[0] == ["meeting:1"] and datas[1] == ["meeting:2"]
    assert datas[2] == ["page:noop", "page:meetings:1"]
    # single page: no pagination row
    kb = meetings_page_keyboard([M(1)], "meetings", 0, 1, "en")
    assert len(kb.inline_keyboard) == 1


# --- guard pure logic ---
def test_status_blocks():
    assert status_blocks("blocked") == "blocked"
    assert status_blocks("deactivated") == "deactivated"
    assert status_blocks("BLOCKED") == "blocked"
    assert status_blocks("active") is None
    assert status_blocks(None) is None
    assert status_blocks("") is None


def test_maintenance_blocks():
    assert maintenance_blocks(False, "true") is True
    assert maintenance_blocks(False, True) is True
    assert maintenance_blocks(False, "false") is False
    assert maintenance_blocks(False, None) is False
    assert maintenance_blocks(False, "") is False
    assert maintenance_blocks(True, "true") is False  # admins pass


# --- profile text ---
def test_build_profile_text_with_usage():
    text = build_profile_text(
        "en", "Test User (@testuser)", 123456789, "English",
        usage={"plan": "Free", "meetings_used": 3, "meetings_limit": 10,
               "minutes_used": 45, "minutes_limit": 300},
        meetings_count=7,
        member_since=datetime(2026, 12, 1, tzinfo=timezone.utc),
        status="active")
    assert "Test User (@testuser)" in text
    assert "123456789" in text
    assert "English" in text
    assert "Free" in text
    assert "3 / 10" in text and "45 / 300" in text
    assert "7" in text and "2026-12-01" in text
    assert t("en", "status_active") in text


def test_build_profile_text_plan_name_and_unlimited():
    text = build_profile_text(
        "en", "A", 1, "English",
        usage={"plan_name": "Pro", "meetings_used": 1, "meetings_limit": None,
               "minutes_used": 2, "minutes_limit": -1},
        meetings_count=1, member_since=None, status="blocked")
    assert "Pro" in text and "1 / ∞" in text and "2 / ∞" in text
    assert t("en", "status_blocked") in text


def test_build_profile_text_no_usage_all_languages():
    for lang in ("ps", "fa", "en"):
        text = build_profile_text(lang, "A", 1, "x", usage=None,
                                  meetings_count=0, status="deactivated")
        assert t(lang, "profile_title") in text
        assert t(lang, "status_deactivated") in text
        assert "—" in text  # unknown plan placeholder, no crash


# --- i18n ---
def test_v2_i18n_keys_all_three_languages():
    for key in V2_KEYS:
        assert key in STRINGS, key
        for lang in ("ps", "fa", "en"):
            assert STRINGS[key].get(lang), (key, lang)
            assert t(lang, key) != key


def test_all_i18n_keys_have_three_languages():
    for key, entry in STRINGS.items():
        assert set(entry) >= {"ps", "fa", "en"}, key
        assert all(entry[lang].strip() for lang in ("ps", "fa", "en")), key


def test_main_menu_has_profile_button():
    datas = [b.callback_data for row in main_menu(False, "en").inline_keyboard for b in row]
    assert "profile" in datas
    assert "admin" not in datas
    datas_admin = [b.callback_data for row in main_menu(True, "ps").inline_keyboard for b in row]
    assert "profile" in datas_admin and "admin" in datas_admin
