"""Admin panel business logic: bootstrap/auth, stats, queries, checks.

All functions take an AsyncSession. Secret values are never returned in
full: :func:`masked_config` shows SET/NOT SET plus at most the last 4
characters of a configured key.
"""
import asyncio
import json
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

import httpx
from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import selectinload

from app.admin.security import hash_password, verify_password
from app.models.entities import (
    Admin, ApiUsage, AuditLog, BackupMetadata, Meeting, SubscriptionPlan,
    Summary, User,
)

LIVE_STATUSES = ("joining", "in_call", "recording", "processing")
MAX_FAILED_LOGINS = 5
LOCK_MINUTES = 15


def utcnow():
    return datetime.now(timezone.utc)


def _aware(dt):
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


# --- audit ---------------------------------------------------------------
async def audit_admin(session, actor, action, detail="", ip=""):
    session.add(AuditLog(telegram_id=0, action=str(action)[:128],
                         detail=str(detail)[:2000], actor=str(actor or "")[:128],
                         ip=str(ip or "")[:64]))
    await session.flush()


# --- bootstrap & authentication ------------------------------------------
async def ensure_bootstrap_admin(session, settings):
    """Create the first super_admin from env config if no admins exist.

    Requires ADMIN_USERNAME plus ADMIN_INITIAL_PASSWORD or
    ADMIN_PASSWORD_HASH. Never creates a default/guessable password.
    Returns the created/existing bootstrap Admin or None.
    """
    existing = (await session.execute(select(func.count(Admin.id)))).scalar() or 0
    if existing:
        return None
    username = str(getattr(settings, "admin_username", "") or "").strip()
    password = str(getattr(settings, "admin_initial_password", "") or "")
    password_hash = str(getattr(settings, "admin_password_hash", "") or "").strip()
    if not username or not (password or password_hash):
        return None
    admin = Admin(username=username,
                  password_hash=password_hash or hash_password(password),
                  role="super_admin", is_active=True)
    session.add(admin)
    await session.flush()
    await audit_admin(session, username, "admin.bootstrap",
                      "super_admin created from environment configuration")
    return admin


async def admin_count(session) -> int:
    return (await session.execute(select(func.count(Admin.id)))).scalar() or 0


async def authenticate_admin(session, settings, username, password, ip=""):
    """Return (admin, error). Handles lockout + audit. Caller commits."""
    await ensure_bootstrap_admin(session, settings)
    username = (username or "").strip()
    admin = (await session.execute(
        select(Admin).where(Admin.username == username))).scalar_one_or_none()
    now = utcnow()
    if admin is not None and admin.locked_until and _aware(admin.locked_until) > now:
        await audit_admin(session, username, "admin.login_locked", "login while locked", ip)
        return None, "Account is temporarily locked after failed attempts. Try again later."
    if admin is None or not admin.is_active or not verify_password(password or "", admin.password_hash):
        if admin is not None and admin.is_active:
            admin.failed_logins = (admin.failed_logins or 0) + 1
            if admin.failed_logins >= MAX_FAILED_LOGINS:
                admin.locked_until = now + timedelta(minutes=LOCK_MINUTES)
                admin.failed_logins = 0
        await audit_admin(session, username or "?", "admin.login_failed",
                          "invalid credentials or inactive account", ip)
        return None, "Invalid username or password."
    admin.failed_logins = 0
    admin.locked_until = None
    admin.last_login_at = now
    await audit_admin(session, admin.username, "admin.login", "login success", ip)
    return admin, ""


async def get_admin_by_username(session, username):
    if not username:
        return None
    return (await session.execute(
        select(Admin).where(Admin.username == username))).scalar_one_or_none()


# --- overview / usage ------------------------------------------------------
async def usage_by_provider(session, since=None):
    q = select(ApiUsage.provider, func.count(ApiUsage.id),
               func.coalesce(func.sum(ApiUsage.minutes), 0.0),
               func.coalesce(func.sum(ApiUsage.tokens), 0),
               func.coalesce(func.sum(ApiUsage.cost_usd), 0.0)).group_by(ApiUsage.provider)
    if since is not None:
        q = q.where(ApiUsage.created_at >= since)
    rows = (await session.execute(q.order_by(ApiUsage.provider))).all()
    return [{"provider": r[0] or "?", "calls": int(r[1]), "minutes": round(float(r[2]), 2),
             "tokens": int(r[3]), "cost_usd": round(float(r[4]), 4)} for r in rows]


async def overview_stats(session):
    now = utcnow()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    cutoff_30d = now - timedelta(days=30)

    async def count(model, *conds):
        q = select(func.count(model.id))
        for c in conds:
            q = q.where(c)
        return (await session.execute(q)).scalar() or 0

    try:
        await session.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
    usage_month = await usage_by_provider(session, since=month_start)
    return {
        "db_ok": db_ok,
        "users_total": await count(User),
        "users_active_30d": await count(
            User, or_(User.last_active_at >= cutoff_30d, User.created_at >= cutoff_30d)),
        "users_blocked": await count(User, User.status == "blocked"),
        "meetings_total": await count(Meeting),
        "meetings_live": await count(Meeting, Meeting.status.in_(LIVE_STATUSES)),
        "meetings_completed": await count(Meeting, Meeting.status == "done"),
        "meetings_failed": await count(Meeting, Meeting.status == "failed"),
        "transcription_minutes": round(float((await session.execute(
            select(func.coalesce(func.sum(Meeting.duration_minutes), 0.0)))).scalar() or 0.0), 1),
        "usage_by_provider": usage_month,
        "estimated_cost_month_usd": round(sum(u["cost_usd"] for u in usage_month), 4),
        "recent_meetings": list((await session.execute(
            select(Meeting).options(selectinload(Meeting.user))
            .order_by(Meeting.created_at.desc()).limit(8))).scalars().all()),
        "recent_audit": list((await session.execute(
            select(AuditLog).order_by(AuditLog.created_at.desc()).limit(8))).scalars().all()),
    }


# --- users -----------------------------------------------------------------
async def list_users(session, q="", status="", plan_id=None, page=1, per_page=20):
    query = select(User)
    count_q = select(func.count(User.id))
    conds = []
    if q:
        like = f"%{q.strip()}%"
        conds.append(or_(User.username.ilike(like), User.first_name.ilike(like),
                         User.language.ilike(like)))
        if q.strip().isdigit():
            conds[-1] = or_(conds[-1], User.telegram_id == int(q.strip()), User.id == int(q.strip()))
    if status:
        conds.append(User.status == status)
    if plan_id:
        conds.append(User.plan_id == int(plan_id))
    for c in conds:
        query = query.where(c)
        count_q = count_q.where(c)
    total = (await session.execute(count_q)).scalar() or 0
    rows = list((await session.execute(
        query.order_by(User.created_at.desc())
        .offset((page - 1) * per_page).limit(per_page))).scalars().all())
    return rows, total


async def get_user_detail(session, user_id):
    user = (await session.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        return None
    meetings = list((await session.execute(
        select(Meeting).where(Meeting.user_id == user.id)
        .order_by(Meeting.created_at.desc()).limit(50))).scalars().all())
    plan = None
    if user.plan_id:
        plan = (await session.execute(
            select(SubscriptionPlan).where(SubscriptionPlan.id == user.plan_id))).scalar_one_or_none()
    usage = {}
    try:
        from app.services.limits import user_usage
        usage = await user_usage(session, user)
    except Exception:
        usage = {}
    api_usage = list((await session.execute(
        select(ApiUsage).where(ApiUsage.user_id == user.id)
        .order_by(ApiUsage.created_at.desc()).limit(20))).scalars().all())
    return {"user": user, "meetings": meetings, "plan": plan,
            "usage": usage, "api_usage": api_usage}


async def list_plans(session):
    return list((await session.execute(
        select(SubscriptionPlan).order_by(SubscriptionPlan.id))).scalars().all())


# --- meetings ----------------------------------------------------------------
async def list_meetings(session, q="", status="", platform="", page=1, per_page=20):
    query = select(Meeting).options(selectinload(Meeting.user))
    count_q = select(func.count(Meeting.id))
    conds = []
    if q:
        like = f"%{q.strip()}%"
        cond = or_(Meeting.title.ilike(like), Meeting.meeting_url.ilike(like),
                   Meeting.provider_bot_id.ilike(like))
        if q.strip().isdigit():
            cond = or_(cond, Meeting.id == int(q.strip()))
        conds.append(cond)
    if status:
        conds.append(Meeting.status == status)
    if platform:
        conds.append(Meeting.platform == platform)
    for c in conds:
        query = query.where(c)
        count_q = count_q.where(c)
    total = (await session.execute(count_q)).scalar() or 0
    rows = list((await session.execute(
        query.order_by(Meeting.created_at.desc())
        .offset((page - 1) * per_page).limit(per_page))).scalars().all())
    return rows, total


def _loads(value, default):
    try:
        out = json.loads(value or "")
        return out if isinstance(out, type(default)) else default
    except Exception:
        return default


async def get_meeting_detail(session, meeting_id):
    meeting = (await session.execute(
        select(Meeting).where(Meeting.id == meeting_id).options(
            selectinload(Meeting.user), selectinload(Meeting.segments),
            selectinload(Meeting.summaries), selectinload(Meeting.action_items))
    )).scalar_one_or_none()
    if meeting is None:
        return None
    summaries = []
    for s in meeting.summaries:
        summaries.append({
            "obj": s, "key_points": _loads(s.key_points_json, []),
            "decisions": _loads(s.decisions_json, []),
            "questions": _loads(s.questions_json, []),
            "extra": _loads(getattr(s, "extra_json", "{}"), {}),
        })
    participants, speakers = [], []
    try:
        from app.models.entities import Participant, Speaker
        participants = list((await session.execute(
            select(Participant).where(Participant.meeting_id == meeting.id))).scalars().all())
        speakers = list((await session.execute(
            select(Speaker).where(Speaker.meeting_id == meeting.id))).scalars().all())
    except Exception:
        pass
    final_summary = next((s for s in meeting.summaries if s.kind == "final"),
                         meeting.summaries[-1] if meeting.summaries else None)
    return {"meeting": meeting, "summaries": summaries,
            "participants": participants, "speakers": speakers,
            "final_summary": final_summary}


async def live_data(session):
    active = list((await session.execute(
        select(Meeting).options(selectinload(Meeting.user))
        .where(Meeting.status.in_(LIVE_STATUSES))
        .order_by(Meeting.created_at.desc()).limit(50))).scalars().all())
    errors = list((await session.execute(
        select(Meeting).options(selectinload(Meeting.user))
        .where(or_(Meeting.status == "failed", Meeting.error_message != ""))
        .order_by(Meeting.created_at.desc()).limit(20))).scalars().all())
    audit = list((await session.execute(
        select(AuditLog).order_by(AuditLog.created_at.desc()).limit(30))).scalars().all())
    return {"active": active, "errors": errors, "audit": audit}


async def list_audit(session, action="", actor="", page=1, per_page=30):
    query = select(AuditLog)
    count_q = select(func.count(AuditLog.id))
    if action:
        query = query.where(AuditLog.action.ilike(f"%{action.strip()}%"))
        count_q = count_q.where(AuditLog.action.ilike(f"%{action.strip()}%"))
    if actor:
        query = query.where(AuditLog.actor.ilike(f"%{actor.strip()}%"))
        count_q = count_q.where(AuditLog.actor.ilike(f"%{actor.strip()}%"))
    total = (await session.execute(count_q)).scalar() or 0
    rows = list((await session.execute(
        query.order_by(AuditLog.created_at.desc())
        .offset((page - 1) * per_page).limit(per_page))).scalars().all())
    return rows, total


async def list_backups(session, limit=30):
    return list((await session.execute(
        select(BackupMetadata).order_by(BackupMetadata.created_at.desc())
        .limit(limit))).scalars().all())


async def list_admins(session):
    return list((await session.execute(
        select(Admin).order_by(Admin.id))).scalars().all())


# --- config status (masked) ---------------------------------------------------
def _masked(value):
    value = str(value or "")
    if not value:
        return {"set": False, "hint": "NOT SET"}
    return {"set": True, "hint": f"SET (…{value[-4:]})" if len(value) > 4 else "SET"}


def masked_config(settings):
    gemini = ""
    try:
        gemini = settings.gemini_key
    except Exception:
        gemini = getattr(settings, "google_api_key", "") or getattr(settings, "gemini_api_key", "")
    rows = [
        ("Telegram bot token", _masked(getattr(settings, "telegram_bot_token", ""))),
        ("Gemini / Google API key", _masked(gemini)),
        ("OpenAI API key", _masked(getattr(settings, "openai_api_key", ""))),
        ("Recall.ai API key", _masked(getattr(settings, "recall_api_key", ""))),
        ("Recall webhook secret", _masked(getattr(settings, "recall_webhook_secret", ""))),
        ("Admin initial password", _masked(getattr(settings, "admin_initial_password", ""))),
        ("Admin password hash", _masked(getattr(settings, "admin_password_hash", ""))),
        ("Session secret", _masked(getattr(settings, "session_secret", ""))),
        ("Database URL", _masked(getattr(settings, "database_url", ""))),
        ("Redis URL", _masked(getattr(settings, "redis_url", ""))),
        ("Public base URL", {"set": bool(getattr(settings, "public_base_url", "")),
                             "hint": getattr(settings, "public_base_url", "") or "NOT SET"}),
        ("AI provider", {"set": True, "hint": str(getattr(settings, "ai_provider", "auto"))}),
        ("Environment", {"set": True, "hint": str(getattr(settings, "environment", ""))}),
        ("Run mode", {"set": True, "hint": str(getattr(settings, "run_mode", ""))}),
    ]
    return [{"name": name, **info} for name, info in rows]


# --- provider connectivity checks (real, lightweight, honest) -----------------
async def _http_check(name, url, headers=None):
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            resp = await client.get(url, headers=headers or {})
        ok = resp.status_code < 400
        return {"service": name, "ok": ok,
                "detail": f"HTTP {resp.status_code}" + ("" if ok else " — check key/quota")}
    except Exception as exc:  # network/DNS/timeout: report honestly
        return {"service": name, "ok": False, "detail": f"{type(exc).__name__}: {exc}"[:300]}


async def check_service(session, settings, name):
    """Run one real lightweight check. Never returns secret values."""
    name = (name or "").strip().lower()
    if name == "database":
        try:
            await session.execute(text("SELECT 1"))
            return {"service": "database", "ok": True, "detail": "SELECT 1 succeeded"}
        except Exception as exc:
            return {"service": "database", "ok": False, "detail": str(exc)[:300]}
    if name == "redis":
        url = str(getattr(settings, "redis_url", "") or "")
        if not url:
            return {"service": "redis", "ok": False, "detail": "REDIS_URL not set (optional)"}
        parsed = urlparse(url)
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(parsed.hostname or "localhost", parsed.port or 6379), 5)
            writer.close()
            return {"service": "redis", "ok": True, "detail": "TCP connection succeeded"}
        except Exception as exc:
            return {"service": "redis", "ok": False, "detail": f"{type(exc).__name__}: {exc}"[:300]}
    if name == "telegram":
        token = str(getattr(settings, "telegram_bot_token", "") or "")
        if not token:
            return {"service": "telegram", "ok": False, "detail": "TELEGRAM_BOT_TOKEN not set"}
        # Token stays in the request path only; never echoed in the result.
        result = await _http_check("telegram", f"https://api.telegram.org/bot{token}/getMe")
        return result
    if name == "gemini":
        key = ""
        try:
            key = settings.gemini_key
        except Exception:
            key = getattr(settings, "google_api_key", "")
        if not key:
            return {"service": "gemini", "ok": False, "detail": "GOOGLE_API_KEY / GEMINI_API_KEY not set"}
        return await _http_check(
            "gemini", "https://generativelanguage.googleapis.com/v1beta/models",
            {"x-goog-api-key": key})
    if name == "openai":
        key = str(getattr(settings, "openai_api_key", "") or "")
        if not key:
            return {"service": "openai", "ok": False, "detail": "OPENAI_API_KEY not set"}
        return await _http_check("openai", "https://api.openai.com/v1/models",
                                 {"Authorization": f"Bearer {key}"})
    if name == "recall":
        key = str(getattr(settings, "recall_api_key", "") or "")
        if not key:
            return {"service": "recall", "ok": False, "detail": "RECALL_API_KEY not set"}
        base = str(getattr(settings, "recall_api_base_url", "https://us-east-1.recall.ai/api/v1")).rstrip("/")
        return await _http_check("recall", f"{base}/bot/",
                                 {"Authorization": f"Token {key}", "Accept": "application/json"})
    return {"service": name or "?", "ok": False, "detail": "unknown service"}
