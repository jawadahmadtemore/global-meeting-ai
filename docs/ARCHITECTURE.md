# Architecture
- `app/main.py` — RUN_MODE=combined|bot|api; combined runs aiogram polling + FastAPI (uvicorn) in one process (Render free Web Service path).
- `app/api.py` — GET /health, POST /webhooks/recall.
- `app/bot/` — aiogram handlers/keyboards/FSM (URL → consent → join).
- `app/services/meeting/` — adapter interface + Recall.ai implementation.
- `app/services/transcription/` — OpenAI transcription (auto language detect, ps/fa/en/ar/ur...).
- `app/services/ai/` — structured JSON analysis, live/final summaries, translation.
- `app/db/`, `app/models/` — SQLAlchemy async, PostgreSQL (asyncpg) or SQLite for dev/tests; Alembic migrations.
- `app/reports/` — PDF (reportlab; limited RTL shaping), DOCX, TXT.
- Background: provider polling fallback, live summaries, retention cleanup.
Redis is optional (not required); FSM uses memory storage — use Redis storage if scaling to multiple instances.
