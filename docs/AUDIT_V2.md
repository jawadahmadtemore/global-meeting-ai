# V2.0 Audit — defects found in v1.1 and fixes applied

Audited: all source files, models, migrations 0001-0002, config, deployment
files, tests (v1.1: 48 tests passing offline).

## Defects found and fixed
1. **Broken dependency pin (critical, fresh installs failed):**
   `pydantic-settings==2.7.0` with `pydantic==2.9.2` (required by
   aiogram 3.13.1) raised ImportError on clean install. Pinned
   `pydantic-settings==2.5.2`; verified in a clean venv.
2. **Migration failures swallowed:** `alembic upgrade head` ran with
   `check=False`; a failed migration let the bot start on a broken schema.
   Now `check=True` — startup fails loudly.
3. **Duplicate webhook processing:** identical Recall events re-added
   transcript segments and re-finalized meetings. Added
   `processed_webhook_events` idempotency table (SHA-256 event key).
4. **Duplicate final reports:** `finalize_meeting` could run twice
   (webhook + polling) and send two reports / overwrite action items.
   Added `final_report_sent_at` guard (`force=True` only for admin retry).
5. **Webhook secret comparison** was plain `!=`; now `hmac.compare_digest`.
6. **RUN_MODE validated too late** (after tasks started) and not in config;
   now validated in Settings (bot|api|combined) plus summary interval and
   admin password length checks. Startup logs a single-polling warning.
7. **Admin menu callback collision:** `admin_cb` filter `startswith("admin")`
   swallowed the exact `admin` menu button. Narrowed to `admin_`.
8. **No usage accounting:** transcription/analysis usage was not recorded;
   added `api_usage` + cost estimates, meeting `duration_minutes`.
9. **Missing indexes:** users.status/created_at, audit actor/created_at,
   usage, notifications, webhook events — added in migration 0003.
10. **DOCX had no RTL formatting:** Pashto/Dari lines now get `w:bidi`/`w:rtl`
    and right alignment. Report text includes executive summary, risks,
    unresolved issues, follow-up and Q&A sections.
11. **No blocked/maintenance/limit enforcement in bot:** added guards,
    plan limits (meetings/minutes per month), `/profile`, pagination.
12. **Settings were env-only:** bot settings now persist in
    `system_settings` and are editable in the admin panel.

## Not defects / honest limits
- Live meeting joining still needs paid Recall.ai + host admission; not
  tested live (no credentials). Gemini/Neon not tested live (no keys).
- Transcription accuracy varies by language/provider; Pashto/Dari are
  supported but not perfect. No claim of perfect recognition.
- JSON backup is application-level; for large Postgres use `pg_dump` too.
- Free Render web service sleeps; scheduled joins/reminders need it awake.
