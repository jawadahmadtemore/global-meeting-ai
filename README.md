# 🌍 GLOBAL MEETING AI

Multilingual AI Meeting Assistant controlled through Telegram. Send a Zoom,
Google Meet, or Microsoft Teams link → (with everyone's consent) a meeting
agent joins via Recall.ai → live transcript + notes in Pashto, Dari, English,
Arabic, Urdu and more → final report with summary, decisions, tasks,
questions → export PDF / DOCX / TXT. No provider key? Send an audio file and
get the same report.

> ⚠️ **Honest status:** This code is complete and tested offline, but it is
> **not operational until you add your own credentials** (BotFather token,
> OpenAI key, Recall.ai key) and test a real meeting. A Telegram bot cannot
> join meetings by itself — live joining needs the paid Recall.ai provider.
> See `docs/MEETING_INTEGRATION.md`.

## Commands
`/start /help /newmeeting /mystatus /meetings /history /settings /language /export /cancel /admin`
Plus: send any audio/voice file for transcription.

## Paid / third-party services required
| Service | Why | Cost note |
|---|---|---|
| Telegram BotFather | bot token | Free |
| OpenAI API (platform.openai.com) | transcription + summaries | Paid usage (whisper + gpt-4o-mini) |
| Recall.ai | meeting agent joins Zoom/Meet/Teams | Paid, per-hour bot usage — check recall.ai pricing |
| Render | hosting + Postgres | Web Service free (sleeps); Background Worker ~$7/mo; **one free Postgres per account** |
| GitHub | code hosting | Free |

> ⚠️ If your Render free Postgres slot is already used (for example by
> `another-project-db`), you cannot create a second free Postgres. Options:
> delete the old DB (data loss!), upgrade to a paid DB, or reuse an existing
> database with a separate database name if your plan allows.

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
- OpenAI: platform.openai.com → API keys → create key; add billing/credits.
- Recall.ai: recall.ai → sign up → dashboard → API key; note your region.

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
DEFAULT_LANGUAGE=en
RETENTION_DAYS=90
ENVIRONMENT=production
LOG_LEVEL=INFO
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
- Uploaded-audio diarization is limited (whisper-1 segments, single label).
- PDF RTL (Pashto/Dari/Arabic/Urdu) rendering is imperfect — use DOCX/TXT.
- Free Render sleeps; free Postgres is one per account.
- Consent + local recording law are your responsibility.

Docs: `docs/ARCHITECTURE.md`, `docs/MEETING_INTEGRATION.md`,
`docs/PRIVACY_CONSENT.md`, `docs/TROUBLESHOOTING.md`.
