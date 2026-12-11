# Troubleshooting
- Bot silent on Render free: service slept (~15 min idle). Open PUBLIC_BASE_URL/health, wait, retry. Paid worker avoids sleep.
- "RECALL_API_KEY not configured": live joining disabled by design; add key or use audio upload.
- Agent stuck in waiting room: host must admit it; check org external-bot policy.
- No transcript: check Recall dashboard, webhook URL = PUBLIC_BASE_URL/webhooks/recall, Render logs; polling fallback runs every 60s.
- OpenAI errors: check key, billing/credits, model names.
- DB errors: DATABASE_URL must be Render Internal URL for same-region service; RUN_MIGRATIONS=true.
- /admin denied: ADMIN_TELEGRAM_IDS must contain your numeric ID (from @userinfobot), then redeploy.
- PDF RTL text imperfect: use DOCX/TXT for Pashto/Dari/Arabic/Urdu.
