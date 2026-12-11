# 🌍 GLOBAL MEETING AI

Multilingual AI Meeting Assistant controlled through Telegram. Send a Zoom,
Google Meet, or Microsoft Teams link → (with everyone's consent) a meeting
agent joins via Recall.ai → live transcript + notes in Pashto, Dari, English,
Arabic, Urdu and more → final report with summary, decisions, tasks,
questions → export PDF / DOCX / TXT. No provider key? Send an audio file and
get the same report.

**Version 2.0.0** — everything in v1.1 (free Gemini AI, Pashto/Dari/English
UI, free Neon Postgres, scheduled meetings, smart Q&A, task reminders, RTL
PDF) **plus a professional web Admin Panel** at `/admin`: overview stats,
user management, meeting management, live monitoring, API/service settings
with masked secrets, bot settings, audit logs, backup/restore, and role-based
access (super admin / administrator / moderator / support / analyst).
Subscription plans (free/basic/professional/enterprise) with monthly meeting
and minute limits are enforced by the bot. No payments are integrated.

> ⚠️ **Honest status:** This code is complete and tested offline, but it is
> **not operational until you add your own credentials** (BotFather token,
> Gemini or OpenAI key, Recall.ai key for live joining) and test a real meeting. A Telegram bot cannot
> join meetings by itself — live joining needs the paid Recall.ai provider.
> See `docs/MEETING_INTEGRATION.md`.

## Commands
`/start /help /newmeeting /schedule /schedules /ask /mystatus /meetings /history /profile /settings /language /export /cancel /admin`
Meeting history is paginated (5 per page, Prev/Next buttons).
Plus: send any audio/voice file for transcription.

## Paid / third-party services required
| Service | Why | Cost note |
|---|---|---|
| Telegram BotFather | bot token | Free |
| Google Gemini (aistudio.google.com) | transcription + summaries + Q&A | **Free tier** key |
| OpenAI API (platform.openai.com) | optional alternative AI | Paid usage (whisper + gpt-4o-mini) |
| Neon Postgres (neon.tech) | database | **Free tier** |
| Recall.ai | meeting agent joins Zoom/Meet/Teams | Paid, per-hour bot usage — check recall.ai pricing |
| Render | hosting + Postgres | Web Service free (sleeps); Background Worker ~$7/mo; **one free Postgres per account** |
| GitHub | code hosting | Free |

> ⚠️ Render free tier allows only ONE free Postgres per account. If yours is
> already used, use **Neon free Postgres** instead (see step 6b) — do not
> delete a database that holds data you need.

## 1) Termux prerequisites (Android)
```bash
pkg update -y && pkg install -y git python unzip
termux-setup-storage
```

## 2) Extract the ZIP
Put `global-meeting-ai.zip` in Downloads, then:
```bash
cd ~/storage/downloads
unzip global-meeting-ai.zip
cd global-meeting-ai
ls
```

## 3) Create GitHub repository
On github.com (phone browser): New repository → name `global-meeting-ai` →
Public or Private → **do not** add README → Create.

## 4) Upload to GitHub from Termux (copy-paste all)
Replace `YOUR_GITHUB_USERNAME` with your own GitHub username. GitHub password = a
Personal Access Token (Settings → Developer settings → Tokens, `repo` scope),
never your account password, and never paste tokens in chat.
```bash
cd ~/storage/downloads/global-meeting-ai
git init
git branch -M main
git config user.name "YOUR_GITHUB_USERNAME"
git config user.email "your-email@example.com"
git add .
git commit -m "GLOBAL MEETING AI v1.0"
git remote add origin https://github.com/YOUR_GITHUB_USERNAME/global-meeting-ai.git
git push -u origin main
```

## 5) Create Telegram bot (BotFather)
Telegram → @BotFather → `/newbot` → name + username ending in `bot` → copy
token into your phone Notes (never in chat/GitHub). Get your numeric ID from
@userinfobot.

## 6) Get API keys
- **Gemini (free, recommended):** aistudio.google.com/apikey → sign in with
  Google → Create API key → copy into your Notes. Set it as `GOOGLE_API_KEY`.
  Free tier has rate limits; audio files up to ~18 MB are transcribed inline.
- OpenAI (optional paid alternative): platform.openai.com → API keys.
- Recall.ai (only for live joining): recall.ai → sign up → dashboard → API key.

## 6b) Free Neon Postgres (if Render free DB slot is used)
1. neon.tech → sign up free → Create project (name: global-meeting-ai).
2. Copy the connection string, looks like:
   `postgresql://user:password@ep-xxxx.neon.tech/dbname?sslmode=require`
3. In Render → your service → Environment → set `DATABASE_URL` to that exact
   string. SSL is handled automatically. Keep `RUN_MIGRATIONS=true` so tables
   are created on first deploy.

## 7) Deploy on Render
1. render.com → New → **Blueprint** → connect GitHub repo `global-meeting-ai`
   → it reads `render.yaml`. **Check prices first:** the Background Worker is
   paid (~$7/mo). For free: delete the worker block from `render.yaml` before
   applying, or delete the worker service after. Free Web Service
   (`RUN_MODE=combined`) runs bot+API together but **sleeps after ~15 min
   idle** (first message may be slow; open `/health` to wake).
2. Postgres: Blueprint creates `global-meeting-ai-db` (see free-slot warning
   above) and wires `DATABASE_URL` automatically.
3. Open the web service → Environment → add every variable below → Save →
   Manual Deploy → Deploy latest commit.
4. After deploy, set `PUBLIC_BASE_URL=https://YOUR-SERVICE.onrender.com` and
   redeploy. Webhook URL for Recall: `https://YOUR-SERVICE.onrender.com/webhooks/recall`.
5. Test: open `https://YOUR-SERVICE.onrender.com/health` → `{"status":"ok"...}`,
   then Telegram `/start`, then a real test meeting (admit the agent from the
   waiting room), and an audio-file upload test.

### Environment variables (whole set, one copyable block)
```text
TELEGRAM_BOT_TOKEN=<from BotFather>
ADMIN_TELEGRAM_IDS=<your numeric Telegram ID>
ALLOWED_TELEGRAM_IDS=
DATABASE_URL=<Render Postgres Internal Database URL>
OPENAI_API_KEY=<from platform.openai.com>
OPENAI_TRANSCRIBE_MODEL=whisper-1
OPENAI_CHAT_MODEL=gpt-4o-mini
RECALL_API_KEY=<from recall.ai>
RECALL_API_BASE_URL=https://us-east-1.recall.ai/api/v1
RECALL_WEBHOOK_SECRET=
PUBLIC_BASE_URL=https://YOUR-SERVICE.onrender.com
RUN_MODE=combined
RUN_MIGRATIONS=true
SUMMARY_INTERVAL_MINUTES=5
DEFAULT_LANGUAGE=ps
RETENTION_DAYS=90
ADMIN_USERNAME=admin
ADMIN_INITIAL_PASSWORD=<long password, remove after first login>
SESSION_SECRET=<long random string>
ENVIRONMENT=production
LOG_LEVEL=INFO
REMINDER_HOURS_BEFORE=24
TIMEZONE=Asia/Kabul
PDF_FONT_PATH=
```
Each one separately in Render: service → Environment → Add Environment Variable.

## 8) Web Admin Panel (`/admin`)
Open `https://YOUR-SERVICE.onrender.com/admin` in your phone browser.

**First login setup (important):**
1. In Render → your service → Environment, set:
   - `ADMIN_USERNAME=admin`
   - `ADMIN_INITIAL_PASSWORD=` a long password (10+ characters) only you know
   - `SESSION_SECRET=` a long random string (type 40+ random characters)
2. Save and redeploy. Open `/admin`, log in with that username/password.
   The first super-admin account is created automatically.
3. Inside the panel, change your password (Admins section), then **remove
   `ADMIN_INITIAL_PASSWORD` from Render** and redeploy.
4. Never share the admin password or put it in GitHub/chat.

Panel sections: Overview, Users (search, block, roles, plans, delete data),
Meetings (transcripts, summaries, cancel/retry, export), Live Monitoring,
Services (masked keys, connection tests, usage/cost), Bot Settings
(maintenance mode, languages, summary interval, limits — saved in DB and read
by the bot), Audit Logs, Backup/Restore (JSON export; restore needs
super-admin + typing RESTORE; treat backup files as secrets), Admins & roles.

**Architecture rule:** ONE Telegram polling instance only. Free path =
`RUN_MODE=combined` web service (bot + API + admin together, sleeps when idle).
Paid split = web `RUN_MODE=api` + worker `RUN_MODE=bot`. Never both polling.

**Estimated monthly cost:** Gemini free tier $0 (rate limits apply) +
Neon free $0 + Render free web $0 (sleeps) = **$0 to start**. Optional:
Render worker ~$7/mo, Recall.ai paid per meeting hour (check recall.ai),
OpenAI paid usage if you choose it instead of Gemini.

## Local run / Docker
```bash
cp .env.example .env   # fill values
docker compose up --build
# or without Docker:
pip install -r requirements.txt
python -m app.main
pytest -q
```

## Security
Secrets only in environment variables; admin passwords are PBKDF2-hashed;
sessions are signed, HttpOnly cookies; forms use CSRF tokens; login locks
after repeated failures; every admin action is audit-logged; user data is
isolated per Telegram account; webhook secret is compared in constant time
and duplicate webhook events are processed once. Keep your GitHub repository
**private** and never commit a real `.env`.

## Limitations
- Live join needs Recall.ai (paid) + host admission; orgs may block bots.
- Uploaded-audio diarization is limited (provider segments, speaker labels
  are best-effort). Gemini inline audio limit ~18 MB per file.
- PDF RTL text is reshaped (arabic-reshaper + python-bidi); best results need
  a Unicode Arabic-script font via `PDF_FONT_PATH` (e.g. Noto Naskh Arabic).
  DOCX/TXT always preserve RTL fully.
- Scheduled meetings/reminders need the service awake at that time (free
  Render sleeps when idle).
- Free Render sleeps; free Postgres is one per account.
- Consent + local recording law are your responsibility.

Docs: `docs/ARCHITECTURE.md`, `docs/MEETING_INTEGRATION.md`,
`docs/PRIVACY_CONSENT.md`, `docs/TROUBLESHOOTING.md`.

## Changelog
### v2.0.0
Web admin panel with RBAC, user/meeting management, live monitoring, service
settings with masked secrets, bot settings in DB, audit logs, JSON
backup/restore; subscription plans + limits; /profile; paginated history;
maintenance/blocked enforcement; webhook deduplication; duplicate final
report guard; migration failures now stop startup; dependency pin fix
(pydantic-settings); extended AI analysis (executive summary, risks,
unresolved issues, follow-up, Q&A); DOCX RTL. See `docs/AUDIT_V2.md`.
### v1.1.0
- Free Google Gemini AI provider (`GOOGLE_API_KEY`, `AI_PROVIDER=auto|gemini|openai`)
  for transcription, summaries, translation, and Q&A; OpenAI still supported.
- Pashto / Dari / English bot UI (`/language`, default Pashto).
- Neon free Postgres support (`DATABASE_URL` with `sslmode=require`).
- `/schedule` + `/schedules`: scheduled meetings (Asia/Kabul time, consent
  captured at scheduling, agent joins automatically).
- `/ask`: smart Q&A over your past meetings with meeting references.
- Task deadline reminders (`REMINDER_HOURS_BEFORE`, default 24).
- RTL-shaped PDF export; optional `PDF_FONT_PATH`.
### v1.0.0
- Initial release: Telegram bot, Recall.ai live joining, OpenAI transcription,
  live notes, final reports, PDF/DOCX/TXT export, history, admin panel.
