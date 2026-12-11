# Meeting Integration — honest explanation

A Telegram bot **cannot by itself** join Zoom/Google Meet/Microsoft Teams.
Official Zoom/Meet/Teams APIs do not provide a generic third-party bot that
joins arbitrary meeting links and streams audio. That is why this project uses
**Recall.ai** (https://www.recall.ai), a meeting-bot provider API supporting
Zoom, Google Meet and Microsoft Teams.

## What you need
1. Recall.ai account + API key (paid; check current pricing/limits on their site — per-hour bot usage pricing applies).
2. Set `RECALL_API_KEY`, `RECALL_API_BASE_URL` (region, default us-east-1), `PUBLIC_BASE_URL`.
3. Webhook: the app passes realtime webhook `PUBLIC_BASE_URL/webhooks/recall` when creating a bot.
   Also configure status webhooks in the Recall dashboard to the same URL if your plan requires it.
4. Optional `RECALL_WEBHOOK_SECRET` checked as header `x-webhook-secret` if your sender supports custom headers.

## Flow
User sends link → URL validated → consent confirmation (required) →
`POST /bot/` on Recall with visible bot name + transcript recording config →
bot appears in waiting room (host must admit) → transcript events via webhook
and/or polling fallback → live notes → final report.

## Limits
- Host may deny admission/recording; some orgs block external bots.
- Waiting-room, passcode and platform policies apply. Never bypass them.
- Without `RECALL_API_KEY`, joining is disabled and the bot says so; audio-file upload transcription still works (needs OpenAI key).
- Speaker names come from meeting participants via Recall. Uploaded audio uses OpenAI segments (no true diarization with whisper-1).
