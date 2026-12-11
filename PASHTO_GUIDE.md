# 🌍 GLOBAL MEETING AI v2.0 — پښتو لارښود

## دا څه دی؟
د Telegram بوټ چې د Zoom / Google Meet / Teams غونډې لنډیز، پرېکړې، کارونه
او راپور درکوي — په پښتو، دري او انګلیسي. اوس ورسره **وېب اډمین پینل** هم
شته چې په موبایل براوزر کې خلاصېږي: `https://YOUR-SERVICE.onrender.com/admin`

## ۱ — ZIP خلاص کړه (Termux)
```bash
cd ~/storage/downloads
unzip global-meeting-ai-v2.zip
cd global-meeting-ai
ls
```

## ۲ — GitHub ته پورته کړه
لومړی په github.com کې **Private** ریپو جوړه کړه (README مه ور اضافه کوه)، بیا:
```bash
git init
git add .
git commit -m "GLOBAL MEETING AI v2.0"
git branch -M main
git remote add origin https://github.com/YOUR_GITHUB_USERNAME/global-meeting-ai.git
git push -u origin main
```
Username ستا GitHub نوم دی، Password ستا Token دی (چټ کې یې مه لېږه).

که مخکې دې ریپو جوړه کړې وي، یوازې اپډېټ ZIP په `~/global-meeting-ai`
کې خلاص کړه او `git add . && git commit -m "v2.0" && git push` ووهه.

## ۳ — کیلي واخله
- **BotFather:** Telegram کې `@BotFather` → `/newbot` → Token په Notes کې وساته
- **Gemini (وړیا):** aistudio.google.com/apikey → کیلي جوړه کړه
- **Neon ډیټابېس (وړیا):** neon.tech → پروژه جوړه کړه → Connection String کاپي کړه
- **Recall.ai (پیسې):** یوازې د ژوندۍ غونډې لپاره؛ وروسته هم کېږي

## ۴ — Render کې Deploy
1. render.com → New → Web Service → خپله GitHub ریپو وټاکه → Docker
2. Environment کې دا ټول یو یو اضافه کړه (لاندې بلاک)
3. Deploy ووهه، بیا `https://YOUR-SERVICE.onrender.com/health` وګوره

⚠️ یوازې **یو** بوټ چلېږي: وړیا لار `RUN_MODE=combined` ده. Worker جلا
پیسې غواړي (~$7/میاشت) او له combined سره یو ځای مه چلوه.

## ۵ — Environment Variables (ټول یو ځای)
```
TELEGRAM_BOT_TOKEN=
ADMIN_TELEGRAM_IDS=
DATABASE_URL=
AI_PROVIDER=auto
GOOGLE_API_KEY=
GEMINI_MODEL=gemini-2.0-flash
OPENAI_API_KEY=
RECALL_API_KEY=
RECALL_WEBHOOK_SECRET=
PUBLIC_BASE_URL=https://YOUR-SERVICE.onrender.com
RUN_MODE=combined
RUN_MIGRATIONS=true
DEFAULT_LANGUAGE=ps
SUMMARY_INTERVAL_MINUTES=5
RETENTION_DAYS=90
ADMIN_USERNAME=admin
ADMIN_INITIAL_PASSWORD=
SESSION_SECRET=
```

## ۶ — اډمین پینل لومړی ننوتل
1. په Render کې `ADMIN_INITIAL_PASSWORD` اوږد پاسورډ وټاکه او
   `SESSION_SECRET` اوږده تصادفي کرښه ولیکه، بیا Redeploy وکړه
2. `https://YOUR-SERVICE.onrender.com/admin` خلاص کړه او ننوځه
3. پاسورډ بدل کړه، بیا `ADMIN_INITIAL_PASSWORD` له Render څخه لرې کړه

## ستونزې
- بوټ ځواب نه ورکوي: Render وړیا سروس ویده کېږي، `/health` خلاص کړه چې ویښ شي
- غږ نه لیکل کېږي: `GOOGLE_API_KEY` وګوره
- ژوندۍ غونډه نه ننوځي: Recall.ai کیلي او د کوربه اجازه پکار ده
- پاسورډ/کیلي هېڅکله په چټ یا GitHub کې مه اچوه؛ ریپو Private ساته
