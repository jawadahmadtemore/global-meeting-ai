# Privacy & Consent
- Recording/transcription requires explicit consent confirmation in the bot before any join attempt. Get consent from ALL participants; obey local law and org/platform policy. The agent joins visibly with a recording notice in its name.
- Data is private per Telegram user; optional allowlist via ALLOWED_TELEGRAM_IDS.
- Retention: per-user days (default 90), auto-delete; manual delete per meeting.
- Secrets only via environment variables; never commit .env; rotate any key pasted in chat.
- Transcripts are sent to OpenAI and meeting audio is processed by Recall.ai — review their data policies before use with sensitive meetings.
