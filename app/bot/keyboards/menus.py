from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from app.core.languages import LANGUAGES

def main_menu(is_admin=False):
    rows = [
        [InlineKeyboardButton(text="🎥 New Meeting", callback_data="newmeeting"),
         InlineKeyboardButton(text="🎙 Upload Audio", callback_data="upload")],
        [InlineKeyboardButton(text="📊 My Status", callback_data="mystatus"),
         InlineKeyboardButton(text="🗂 Meetings / History", callback_data="meetings")],
        [InlineKeyboardButton(text="⚙️ Settings", callback_data="settings"),
         InlineKeyboardButton(text="🌐 Language", callback_data="language")],
        [InlineKeyboardButton(text="❓ Help", callback_data="help")],
    ]
    if is_admin: rows.append([InlineKeyboardButton(text="🛠 Admin Panel", callback_data="admin")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def consent_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ I confirm all participants consent to recording & transcription", callback_data="consent_yes")],
        [InlineKeyboardButton(text="❌ Cancel", callback_data="consent_no")],
    ])

def language_keyboard():
    rows, row = [], []
    for code, name in LANGUAGES.items():
        row.append(InlineKeyboardButton(text=name, callback_data=f"lang:{code}"))
        if len(row) == 2: rows.append(row); row = []
    if row: rows.append(row)
    return InlineKeyboardMarkup(inline_keyboard=rows)

def meeting_actions(meeting_id, active=False):
    rows = [[InlineKeyboardButton(text="📄 Report", callback_data=f"report:{meeting_id}"),
             InlineKeyboardButton(text="📝 Transcript", callback_data=f"transcript:{meeting_id}")],
            [InlineKeyboardButton(text="⬇️ PDF", callback_data=f"export:pdf:{meeting_id}"),
             InlineKeyboardButton(text="⬇️ DOCX", callback_data=f"export:docx:{meeting_id}"),
             InlineKeyboardButton(text="⬇️ TXT", callback_data=f"export:txt:{meeting_id}")],
            [InlineKeyboardButton(text="🌐 Translate Report", callback_data=f"translate:{meeting_id}"),
             InlineKeyboardButton(text="🗑 Delete", callback_data=f"delete:{meeting_id}")]]
    if active:
        rows.insert(0, [InlineKeyboardButton(text="⏹ Leave / Cancel Meeting", callback_data=f"leave:{meeting_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def settings_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🌐 Language", callback_data="language")],
        [InlineKeyboardButton(text="⏱ Summary every 5 min", callback_data="interval:5"),
         InlineKeyboardButton(text="⏱ Summary every 10 min", callback_data="interval:10")],
        [InlineKeyboardButton(text="🗓 Keep data 30 days", callback_data="retention:30"),
         InlineKeyboardButton(text="🗓 Keep data 90 days", callback_data="retention:90")],
        [InlineKeyboardButton(text="⬅️ Main Menu", callback_data="menu")],
    ])

def admin_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Statistics", callback_data="admin_stats"),
         InlineKeyboardButton(text="👥 Users", callback_data="admin_users")],
        [InlineKeyboardButton(text="🔧 Config Status", callback_data="admin_config"),
         InlineKeyboardButton(text="⬅️ Main Menu", callback_data="menu")],
    ])
