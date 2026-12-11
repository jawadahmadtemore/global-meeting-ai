"""Bot UI translations: Pashto (ps), Dari (fa), English (en).

Other report languages (ar/ur/...) fall back to English UI while reports
are still generated in the chosen language.
"""

UI_LANGUAGES = ("ps", "fa", "en")

STRINGS = {
    "welcome": {
        "ps": "السلام علیکم {name}! 🌍\nGLOBAL MEETING AI ته ښه راغلاست.\nژبه: {language}",
        "fa": "سلام {name}! 🌍\nبه GLOBAL MEETING AI خوش آمدید.\nزبان: {language}",
        "en": "Assalamu alaikum {name}! 🌍\nWelcome to GLOBAL MEETING AI.\nLanguage: {language}",
    },
    "help": {
        "ps": "🌍 GLOBAL MEETING AI\nد Zoom / Google Meet / Teams لینک راولېږه — د ټولو ګډونوالو په رضایت سره به استازی غونډې ته ننوځي، په پښتو، دري، انګلیسي، عربي، اردو او نورو ژبو به یې ولیکي، ژوندي یادښتونه او وروستی راپور به درکړي.\n\nکمانډونه:\n/newmeeting — په لینک غونډې ته ننوتل\n/schedule — غونډه مهالوېش کول\n/schedules — زما مهالوېشونه\n/ask — له زړو غونډو پوښتنه\n/mystatus — فعالې غونډې\n/meetings — تاریخ او راپورونه\n/history — په تاریخ کې لټون\n/settings — تنظیمات\n/language — ژبه\n/export — وروستی راپور\n/cancel — لغوه کول\n/admin — مدیر برخه\n\nژوندۍ غونډه نه ده تنظیم شوې؟ د غږ فایل راولېږه، راپور به یې جوړ کړم.",
        "fa": "🌍 GLOBAL MEETING AI\nلینک Zoom / Google Meet / Teams را بفرستید — با رضایت همه اشتراک‌کنندگان، نماینده وارد جلسه می‌شود، به پشتو، دری، انگلیسی، عربی، اردو و زبان‌های دیگر می‌نویسد، یادداشت زنده و گزارش نهایی می‌دهد.\n\nدستورها:\n/newmeeting — ورود به جلسه با لینک\n/schedule — زمان‌بندی جلسه\n/schedules — زمان‌بندی‌های من\n/ask — پرسش از جلسه‌های گذشته\n/mystatus — جلسه‌های فعال\n/meetings — تاریخچه و گزارش‌ها\n/history — جستجو در تاریخچه\n/settings — تنظیمات\n/language — زبان\n/export — گزارش اخیر\n/cancel — لغو\n/admin — بخش مدیر\n\nجلسه زنده تنظیم نشده؟ فایل صوتی بفرستید، گزارشش را می‌سازم.",
        "en": "🌍 GLOBAL MEETING AI\nSend a Zoom / Google Meet / Teams link and (with everyone's consent) the meeting agent joins, transcribes in Pashto, Dari, English, Arabic, Urdu & more, sends live notes, and gives a final report.\n\nCommands:\n/newmeeting — join a meeting by link\n/schedule — schedule a meeting\n/schedules — my scheduled meetings\n/ask — ask about past meetings\n/mystatus — your active meetings\n/meetings — history & exports\n/history — search history\n/settings — language, summary interval, retention\n/language — report language\n/export — export latest meeting\n/cancel — cancel current action / leave\n/admin — admin panel (admins only)\n\nNo live-meeting provider configured? Send an audio/voice file and it will be transcribed into a report.",
    },
    "btn_new_meeting": {"ps": "🎥 نوې غونډه", "fa": "🎥 جلسه جدید", "en": "🎥 New Meeting"},
    "btn_upload": {"ps": "🎙 غږ پورته کول", "fa": "🎙 ارسال صدا", "en": "🎙 Upload Audio"},
    "btn_schedule": {"ps": "🗓 مهالوېش", "fa": "🗓 زمان‌بندی", "en": "🗓 Schedule"},
    "btn_ask": {"ps": "🤖 پوښتنه وکړه", "fa": "🤖 بپرس", "en": "🤖 Ask AI"},
    "btn_status": {"ps": "📊 زما حالت", "fa": "📊 وضعیت من", "en": "📊 My Status"},
    "btn_meetings": {"ps": "🗂 غونډې / تاریخ", "fa": "🗂 جلسه‌ها / تاریخچه", "en": "🗂 Meetings / History"},
    "btn_settings": {"ps": "⚙️ تنظیمات", "fa": "⚙️ تنظیمات", "en": "⚙️ Settings"},
    "btn_language": {"ps": "🌐 ژبه", "fa": "🌐 زبان", "en": "🌐 Language"},
    "btn_help": {"ps": "❓ مرسته", "fa": "❓ کمک", "en": "❓ Help"},
    "btn_admin": {"ps": "🛠 مدیر برخه", "fa": "🛠 بخش مدیر", "en": "🛠 Admin Panel"},
    "btn_report": {"ps": "📄 راپور", "fa": "📄 گزارش", "en": "📄 Report"},
    "btn_transcript": {"ps": "📝 متن", "fa": "📝 متن", "en": "📝 Transcript"},
    "btn_translate": {"ps": "🌐 راپور وژباړه", "fa": "🌐 ترجمه گزارش", "en": "🌐 Translate Report"},
    "btn_delete": {"ps": "🗑 ډیلیټ", "fa": "🗑 حذف", "en": "🗑 Delete"},
    "btn_leave": {"ps": "⏹ وتل / لغوه کول", "fa": "⏹ خروج / لغو", "en": "⏹ Leave / Cancel Meeting"},
    "btn_main_menu": {"ps": "⬅️ اصلي مینو", "fa": "⬅️ منوی اصلی", "en": "⬅️ Main Menu"},
    "btn_consent_yes": {
        "ps": "✅ تاییدوم چې ټول ګډونوال د ثبت او لیکلو رضایت لري",
        "fa": "✅ تأیید می‌کنم همه اشتراک‌کنندگان به ضبط و نوشتن رضایت دارند",
        "en": "✅ I confirm all participants consent to recording & transcription"},
    "btn_cancel": {"ps": "❌ لغوه کړه", "fa": "❌ لغو", "en": "❌ Cancel"},
    "main_menu": {"ps": "اصلي مینو", "fa": "منوی اصلی", "en": "Main menu"},
    "denied": {"ps": "⛔ ته په اجازه‌لیست کې نه یې. له مدیر سره اړیکه ونیسه.",
               "fa": "⛔ شما در فهرست مجاز نیستید. با مدیر تماس بگیرید.",
               "en": "⛔ You are not on the allowlist. Contact the admin."},
    "cancelled": {"ps": "لغوه شو.", "fa": "لغو شد.", "en": "Cancelled."},
    "send_link": {"ps": "🎥 د غونډې بشپړ لینک راولېږه (Zoom / Google Meet / Microsoft Teams):",
                  "fa": "🎥 لینک کامل جلسه را بفرستید (Zoom / Google Meet / Microsoft Teams):",
                  "en": "🎥 Send the full meeting link (Zoom / Google Meet / Microsoft Teams):"},
    "invalid_link": {"ps": "❌ {error}\nسم لینک راولېږه یا /cancel ووهه.",
                     "fa": "❌ {error}\nلینک درست بفرستید یا /cancel بزنید.",
                     "en": "❌ {error}\nSend a valid link or /cancel."},
    "consent_required": {
        "ps": "✅ د {platform} لینک ومنل شو.\n\n⚠️ رضایت اړین دی\nاستازی به په ښکاره ډول ننوځي، ثبت او لیکل به کوي. ته باید تایید کړې چې هر ګډونوال رضایت لري او د خپلې ادارې تګلاره او سیمه‌ییز قانون مراعاتوې.",
        "fa": "✅ لینک {platform} پذیرفته شد.\n\n⚠️ رضایت لازم است\nنماینده به‌صورت آشکار وارد می‌شود، ضبط و می‌نویسد. باید تأیید کنید که هر اشتراک‌کننده رضایت دارد و پالیسی سازمان و قانون محل را رعایت می‌کنید.",
        "en": "✅ {platform} link accepted.\n\n⚠️ CONSENT REQUIRED\nThe agent will join visibly, record and transcribe. You must confirm every participant consents, and follow your platform/organization policy and local law."},
    "consent_no": {"ps": "لغوه شو — هېڅ غونډې ته ننوتل ونشول.", "fa": "لغو شد — وارد هیچ جلسه‌ای نشد.", "en": "Cancelled — no meeting joined."},
    "session_expired": {"ps": "وخت ختم شو. بیا /newmeeting ووهه.", "fa": "زمان تمام شد. دوباره /newmeeting بزنید.", "en": "Session expired. Use /newmeeting again."},
    "joining": {"ps": "🤖 استازی ننوځي (غونډه #{id}، حالت: {status}).\nکه وغوښتل شي له انتظار خونې یې ومنه. ژوندي یادښتونه هر {minutes} دقیقې. /mystatus ووهه.",
                "fa": "🤖 نماینده وارد می‌شود (جلسه #{id}، وضعیت: {status}).\nاگر خواسته شد از اتاق انتظار بپذیرید. یادداشت زنده هر {minutes} دقیقه. /mystatus بزنید.",
                "en": "🤖 Meeting agent is joining (meeting #{id}, status: {status}).\nAdmit it from the waiting room if asked. Live notes every {minutes} min. Use /mystatus."},
    "join_not_configured": {"ps": "⚠️ {error}\n\nستا د غونډې ریکارډ #{id} خوندي شو خو هېڅ استازی ونه ننوت. بدیل: دلته د غږ فایل راولېږه، راپور به یې جوړ کړم.",
                            "fa": "⚠️ {error}\n\nرکورد جلسه #{id} ذخیره شد اما هیچ نماینده‌ای وارد نشد. بدیل: فایل صوتی اینجا بفرستید، گزارشش را می‌سازم.",
                            "en": "⚠️ {error}\n\nYour meeting record #{id} was saved but NO agent joined. Alternative: send an audio/voice file here and I will transcribe it into a report."},
    "join_failed": {"ps": "❌ غونډې ته ننوتل ونشول.\n{error}\nلینک، د انتظار خونې تنظیمات او د خدمت حساب وګوره.",
                    "fa": "❌ ورود به جلسه نشد.\n{error}\nلینک، تنظیمات اتاق انتظار و حساب خدمت را بررسی کنید.",
                    "en": "❌ Could not join the meeting.\n{error}\nCheck the link, waiting-room/admission settings, and provider account."},
    "live_not_configured": {"ps": "\n\n⚠️ ژوندۍ غونډې ته ننوتل لا نه دي تنظیم شوي (RECALL_API_KEY نشته). ته بیا هم د غږ فایل د لیکلو لپاره لېږلای شې.",
                            "fa": "\n\n⚠️ ورود به جلسه زنده هنوز تنظیم نشده (RECALL_API_KEY نیست). باز هم می‌توانید فایل صوتی برای نوشتن بفرستید.",
                            "en": "\n\n⚠️ Live meeting joining is NOT configured yet (RECALL_API_KEY missing). You can still send an audio file for transcription."},
    "no_active": {"ps": "فعاله غونډه نشته. /newmeeting ووهه.", "fa": "جلسه فعال نیست. /newmeeting بزنید.", "en": "No active meeting. Use /newmeeting."},
    "no_meetings": {"ps": "هېڅ غونډه ونه موندل شوه. /newmeeting ووهه یا غږ راولېږه.",
                    "fa": "هیچ جلسه‌ای یافت نشد. /newmeeting بزنید یا صدا بفرستید.",
                    "en": "No meetings found. Use /newmeeting or send an audio file."},
    "search_prompt": {"ps": "🔎 د لټون ټکی راولېږه (سرلیک/پلاتفارم/حالت)، یا د ټولو لپاره /meetings:",
                      "fa": "🔎 کلمه جستجو را بفرستید (عنوان/پلتفرم/وضعیت)، یا برای همه /meetings:",
                      "en": "🔎 Send a search word (title/platform/status), or /meetings for all:"},
    "choose_language": {"ps": "🌐 ژبه وټاکه:", "fa": "🌐 زبان را انتخاب کنید:", "en": "🌐 Choose language:"},
    "language_set": {"ps": "✅ ژبه {language} شوه", "fa": "✅ زبان {language} شد", "en": "✅ Language set to {language}"},
    "settings_title": {"ps": "⚙️ تنظیمات\nژبه: {language}\nژوندی لنډیز: هر {minutes} دقیقې\nساتنه: {days} ورځې",
                       "fa": "⚙️ تنظیمات\nزبان: {language}\nخلاصه زنده: هر {minutes} دقیقه\nنگهداری: {days} روز",
                       "en": "⚙️ Settings\nLanguage: {language}\nLive summary: every {minutes} min\nRetention: {days} days"},
    "interval_set": {"ps": "✅ ژوندی لنډیز هر {minutes} دقیقې.", "fa": "✅ خلاصه زنده هر {minutes} دقیقه.", "en": "✅ Live summary every {minutes} minutes."},
    "retention_set": {"ps": "✅ د معلوماتو ساتنه {days} ورځې شوه. زړې غونډې پخپله ډیلیټ کېږي.",
                      "fa": "✅ نگهداری داده‌ها {days} روز شد. جلسه‌های قدیمی خودکار حذف می‌شوند.",
                      "en": "✅ Data retention set to {days} days. Older meetings are auto-deleted."},
    "export_prompt": {"ps": "د #{id} غونډې راپور:", "fa": "گزارش جلسه #{id}:", "en": "Export meeting #{id}:"},
    "no_export": {"ps": "لا د راپور لپاره غونډه نشته.", "fa": "هنوز جلسه‌ای برای گزارش نیست.", "en": "No meeting to export yet."},
    "not_found": {"ps": "ونه موندل شو", "fa": "یافت نشد", "en": "Not found"},
    "no_transcript": {"ps": "لا متن نشته.", "fa": "هنوز متنی نیست.", "en": "No transcript yet."},
    "translating": {"ps": "ژباړل کېږي…", "fa": "ترجمه می‌شود…", "en": "Translating…"},
    "deleted": {"ps": "🗑 #{id} غونډه د تل لپاره ډیلیټ شوه.", "fa": "🗑 جلسه #{id} برای همیشه حذف شد.", "en": "🗑 Meeting #{id} permanently deleted."},
    "left": {"ps": "⏹ #{id} غونډه لغوه شوه / استازی وځي.", "fa": "⏹ جلسه #{id} لغو شد / نماینده خارج می‌شود.", "en": "⏹ Meeting #{id} cancelled / agent leaving."},
    "send_audio_now": {"ps": "🎙 اوس د غږ فایل راولېږه، زه به یې ولیکم.",
                       "fa": "🎙 حالا فایل صوتی بفرستید، می‌نویسمش.",
                       "en": "🎙 Send an audio or voice file now and I will transcribe it."},
    "audio_only": {"ps": "د غږ فایل راولېږه (mp3, m4a, wav, ogg) یا په /newmeeting سره د غونډې لینک.",
                   "fa": "فایل صوتی بفرستید (mp3, m4a, wav, ogg) یا با /newmeeting لینک جلسه.",
                   "en": "Send an audio/voice file (mp3, m4a, wav, ogg) or a meeting link via /newmeeting."},
    "file_too_large": {"ps": "❌ فایل ډېر لوی دی (تر {mb} MB).", "fa": "❌ فایل خیلی بزرگ است (حداکثر {mb} MB).", "en": "❌ File too large (max {mb} MB)."},
    "transcribing": {"ps": "🎙 لیکل کېږي… یو څه وخت نیسي.", "fa": "🎙 نوشته می‌شود… کمی وقت می‌گیرد.", "en": "🎙 Transcribing… this can take a minute."},
    "audio_done": {"ps": "✅ بشپړ شو. غونډه #{id}", "fa": "✅ تمام شد. جلسه #{id}", "en": "✅ Done. Meeting #{id}"},
    "admin_only": {"ps": "⛔ یوازې مدیر. په Render کې ADMIN_TELEGRAM_IDS تنظیم کړه.",
                   "fa": "⛔ فقط مدیر. در Render، ADMIN_TELEGRAM_IDS را تنظیم کنید.",
                   "en": "⛔ Admins only. Set ADMIN_TELEGRAM_IDS in Render env vars."},
    "admin_title": {"ps": "🛠 مدیر برخه", "fa": "🛠 بخش مدیر", "en": "🛠 Admin Panel"},
    "schedule_send_link": {"ps": "🗓 د مهالوېش لپاره د غونډې لینک راولېږه (Zoom / Google Meet / Teams):",
                           "fa": "🗓 برای زمان‌بندی، لینک جلسه را بفرستید (Zoom / Google Meet / Teams):",
                           "en": "🗓 Send the meeting link to schedule (Zoom / Google Meet / Teams):"},
    "schedule_send_time": {"ps": "✅ د {platform} لینک ومنل شو.\nاوس نېټه او وخت راولېږه (د کابل وخت). بېلګې:\n2026-12-12 15:30\ntomorrow 15:30\n+2h",
                           "fa": "✅ لینک {platform} پذیرفته شد.\nحالا تاریخ و ساعت را بفرستید (وقت کابل). مثال‌ها:\n2026-12-12 15:30\ntomorrow 15:30\n+2h",
                           "en": "✅ {platform} link accepted.\nNow send date & time (Kabul time). Examples:\n2026-12-12 15:30\ntomorrow 15:30\n+2h"},
    "schedule_bad_time": {"ps": "❌ {error}\nبیا هڅه وکړه یا /cancel ووهه.", "fa": "❌ {error}\nدوباره کوشش کنید یا /cancel بزنید.", "en": "❌ {error}\nTry again or /cancel."},
    "schedule_past": {"ps": "❌ دا وخت تېر شوی دی. راتلونکی وخت راولېږه.", "fa": "❌ این وقت گذشته است. وقت آینده بفرستید.", "en": "❌ That time is in the past. Send a future time."},
    "schedule_consent": {"ps": "🗓 غونډه به په {when} (د کابل وخت) پیل شي.\n\n⚠️ رضایت اړین دی — استازی به ثبت او لیکل کوي. تایید کړه چې ټول ګډونوال رضایت لري.",
                         "fa": "🗓 جلسه در {when} (وقت کابل) شروع می‌شود.\n\n⚠️ رضایت لازم است — نماینده ضبط و می‌نویسد. تأیید کنید همه اشتراک‌کنندگان رضایت دارند.",
                         "en": "🗓 Meeting will start at {when} (Kabul time).\n\n⚠️ CONSENT REQUIRED — the agent will record & transcribe. Confirm all participants consent."},
    "schedule_saved": {"ps": "✅ مهالوېش خوندي شو (#{id}) — {when} (د کابل وخت).\nپه هغه وخت کې به استازی پخپله ننوځي. /schedules ووهه.",
                       "fa": "✅ زمان‌بندی ذخیره شد (#{id}) — {when} (وقت کابل).\nدر آن وقت نماینده خودش وارد می‌شود. /schedules بزنید.",
                       "en": "✅ Scheduled (#{id}) — {when} (Kabul time).\nThe agent will join automatically then. Use /schedules."},
    "no_schedules": {"ps": "مهالوېش نشته. /schedule ووهه.", "fa": "زمان‌بندی نیست. /schedule بزنید.", "en": "No scheduled meetings. Use /schedule."},
    "schedule_cancelled": {"ps": "🗑 مهالوېش #{id} لغوه شو.", "fa": "🗑 زمان‌بندی #{id} لغو شد.", "en": "🗑 Schedule #{id} cancelled."},
    "btn_cancel_schedule": {"ps": "🗑 لغوه کړه", "fa": "🗑 لغو", "en": "🗑 Cancel"},
    "ask_prompt": {"ps": "🤖 خپله پوښتنه راولېږه — زه به ستا په زړو غونډو کې ځواب ولټوم:",
                   "fa": "🤖 پرسش خود را بفرستید — در جلسه‌های گذشته‌تان جواب را می‌جویم:",
                   "en": "🤖 Send your question — I will search your past meetings for the answer:"},
    "ask_searching": {"ps": "🔎 په غونډو کې لټون کېږي…", "fa": "🔎 در جلسه‌ها جستجو می‌شود…", "en": "🔎 Searching your meetings…"},
    "ask_no_data": {"ps": "لا دې هېڅ غونډه نشته چې پکې ولټوم. لومړی /newmeeting ووهه یا غږ راولېږه.",
                    "fa": "هنوز هیچ جلسه‌ای ندارید که در آن بجویم. اول /newmeeting بزنید یا صدا بفرستید.",
                    "en": "You have no meetings yet to search. Use /newmeeting or send an audio file first."},
    "ai_not_configured": {"ps": "❌ AI نه دی تنظیم شوی. په Render کې GOOGLE_API_KEY (وړیا Gemini) یا OPENAI_API_KEY واچوه.",
                          "fa": "❌ AI تنظیم نشده. در Render، GOOGLE_API_KEY (Gemini رایگان) یا OPENAI_API_KEY بگذارید.",
                          "en": "❌ AI is not configured. Set GOOGLE_API_KEY (free Gemini) or OPENAI_API_KEY in Render."},
    "reminder": {"ps": "⏰ یادونه: کار «{task}»{owner} — وروستی وخت: {deadline} (غونډه #{id})",
                 "fa": "⏰ یادآوری: کار «{task}»{owner} — مهلت: {deadline} (جلسه #{id})",
                 "en": "⏰ Reminder: task \"{task}\"{owner} — deadline: {deadline} (meeting #{id})"},
    "scheduled_starting": {"ps": "🗓 ستا مهالوېش شوې غونډه اوس پیلېږي…", "fa": "🗓 جلسه زمان‌بندی‌شده شما حالا شروع می‌شود…", "en": "🗓 Your scheduled meeting is starting now…"},
}


def normalize_ui_lang(code: str | None) -> str:
    code = (code or "ps").lower()
    return code if code in UI_LANGUAGES else "en"


def t(lang: str | None, key: str, **kwargs) -> str:
    entry = STRINGS.get(key, {})
    text = entry.get(normalize_ui_lang(lang)) or entry.get("en") or key
    if kwargs:
        try:
            return text.format(**kwargs)
        except (KeyError, IndexError):
            return text
    return text
