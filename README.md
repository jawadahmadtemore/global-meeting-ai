# 🌍 GLOBAL MEETING AI

Multilingual AI Meeting Assistant controlled through Telegram. Send a Zoom,
Google Meet, or Microsoft Teams link → (with everyone's consent) a meeting
agent joins via Recall.ai → live transcript + notes in Pashto, Dari, English,
Arabic, Urdu and more → final report with summary, decisions, tasks,
questions → export PDF / DOCX / TXT. No provider key? Send an audio file and
get the same report.

**Version 1.1.0** — free Gemini AI, Pashto/Dari/English UI, free Neon
Postgres, scheduled meetings, smart Q&A over history, task reminders,
RTL-shaped PDF export.

> ⚠️ **Honest status:** This code is complete and tested offline, but it is
> **not operational until you add your own credentials** (BotFather token,
> Gemini or OpenAI key, Recall.ai key for live joining) and test a real meeting. A Telegram bot cannot
> join meetings by itself — live joining needs the paid Recall.ai provider.
> See `docs/MEETING_INTEGRATION.md`.

## Commands
`/start /help /newmeeting /schedule /schedules /ask /mystatus /meetings /history /settings /language /export /cancel /admin`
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
ENVIRONMENT=production
LOG_LEVEL=INFO
REMINDER_HOURS_BEFORE=24
TIMEZONE=Asia/Kabul
PDF_FONT_PATH=
```
Each one separately in Render: service → Environment → Add Environment Variable.

## Local run / Docker
```bash
cp .env.example .env   # fill values
docker compose up --build
# or without Docker:
pip install -r requirements.txt
python -m app.main
pytest -q
```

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
