from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from app.core.languages import LANGUAGES
from app.core.i18n import t


def main_menu(is_admin=False, lang="ps"):
    rows = [
        [InlineKeyboardButton(text=t(lang, "btn_new_meeting"), callback_data="newmeeting"),
         InlineKeyboardButton(text=t(lang, "btn_upload"), callback_data="upload")],
        [InlineKeyboardButton(text=t(lang, "btn_schedule"), callback_data="schedule"),
         InlineKeyboardButton(text=t(lang, "btn_ask"), callback_data="ask")],
        [InlineKeyboardButton(text=t(lang, "btn_status"), callback_data="mystatus"),
         InlineKeyboardButton(text=t(lang, "btn_meetings"), callback_data="meetings")],
        [InlineKeyboardButton(text=t(lang, "btn_settings"), callback_data="settings"),
         InlineKeyboardButton(text=t(lang, "btn_language"), callback_data="language")],
        [InlineKeyboardButton(text=t(lang, "btn_help"), callback_data="help")],
    ]
    if is_admin:
        rows.append([InlineKeyboardButton(text=t(lang, "btn_admin"), callback_data="admin")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def consent_keyboard(lang="ps"):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t(lang, "btn_consent_yes"), callback_data="consent_yes")],
        [InlineKeyboardButton(text=t(lang, "btn_cancel"), callback_data="consent_no")],
    ])


def schedule_consent_keyboard(lang="ps"):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t(lang, "btn_consent_yes"), callback_data="schedule_consent_yes")],
        [InlineKeyboardButton(text=t(lang, "btn_cancel"), callback_data="consent_no")],
    ])


def schedule_actions(schedule_id, lang="ps"):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t(lang, "btn_cancel_schedule"),
                              callback_data=f"schedule_cancel:{schedule_id}")],
    ])


def language_keyboard():
    rows, row = [], []
    for code, name in LANGUAGES.items():
        row.append(InlineKeyboardButton(text=name, callback_data=f"lang:{code}"))
        if len(row) == 2:
            rows.append(row); row = []
    if row:
        rows.append(row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def meeting_actions(meeting_id, active=False, lang="ps"):
    rows = [[InlineKeyboardButton(text=t(lang, "btn_report"), callback_data=f"report:{meeting_id}"),
             InlineKeyboardButton(text=t(lang, "btn_transcript"), callback_data=f"transcript:{meeting_id}")],
            [InlineKeyboardButton(text="⬇️ PDF", callback_data=f"export:pdf:{meeting_id}"),
             InlineKeyboardButton(text="⬇️ DOCX", callback_data=f"export:docx:{meeting_id}"),
             InlineKeyboardButton(text="⬇️ TXT", callback_data=f"export:txt:{meeting_id}")],
            [InlineKeyboardButton(text=t(lang, "btn_translate"), callback_data=f"translate:{meeting_id}"),
             InlineKeyboardButton(text=t(lang, "btn_delete"), callback_data=f"delete:{meeting_id}")]]
    if active:
        rows.insert(0, [InlineKeyboardButton(text=t(lang, "btn_leave"), callback_data=f"leave:{meeting_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def settings_keyboard(lang="ps"):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t(lang, "btn_language"), callback_data="language")],
        [InlineKeyboardButton(text="⏱ 5 min", callback_data="interval:5"),
         InlineKeyboardButton(text="⏱ 10 min", callback_data="interval:10")],
        [InlineKeyboardButton(text="🗓 30 days", callback_data="retention:30"),
         InlineKeyboardButton(text="🗓 90 days", callback_data="retention:90")],
        [InlineKeyboardButton(text=t(lang, "btn_main_menu"), callback_data="menu")],
    ])


def admin_keyboard(lang="ps"):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Statistics", callback_data="admin_stats"),
         InlineKeyboardButton(text="👥 Users", callback_data="admin_users")],
        [InlineKeyboardButton(text="🔧 Config Status", callback_data="admin_config"),
         InlineKeyboardButton(text=t(lang, "btn_main_menu"), callback_data="menu")],
    ])
