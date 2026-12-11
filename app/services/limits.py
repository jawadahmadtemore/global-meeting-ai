"""Subscription plans + usage limits (no payments; admin assigns plans)."""
from datetime import datetime, timezone
from sqlalchemy import select, func
from app.models.entities import Meeting, SubscriptionPlan, ApiUsage

DEFAULT_PLANS = [
    ("free", 10, 300, 0.0),
    ("basic", 50, 1500, 0.0),
    ("professional", 200, 6000, 0.0),
    ("enterprise", 100000, 1000000, 0.0),
]

async def seed_plans(session):
    for name, meetings, minutes, price in DEFAULT_PLANS:
        exists = (await session.execute(select(SubscriptionPlan).where(SubscriptionPlan.name == name))).scalar_one_or_none()
        if exists is None:
            session.add(SubscriptionPlan(name=name, meetings_per_month=meetings,
                                         minutes_per_month=minutes, price_usd=price))
    await session.flush()

async def get_user_plan(session, user):
    if getattr(user, "plan_id", None):
        plan = (await session.execute(select(SubscriptionPlan).where(SubscriptionPlan.id == user.plan_id))).scalar_one_or_none()
        if plan: return plan
    return (await session.execute(select(SubscriptionPlan).where(SubscriptionPlan.name == "free"))).scalar_one_or_none()

def _month_start():
    now = datetime.now(timezone.utc)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

async def user_usage(session, user) -> dict:
    plan = await get_user_plan(session, user)
    since = _month_start()
    meetings_used = (await session.execute(select(func.count(Meeting.id)).where(
        Meeting.user_id == user.id, Meeting.created_at >= since))).scalar() or 0
    minutes_used = (await session.execute(select(func.coalesce(func.sum(Meeting.duration_minutes), 0.0)).where(
        Meeting.user_id == user.id, Meeting.created_at >= since))).scalar() or 0.0
    return {
        "plan": plan.name if plan else "free",
        "meetings_used": int(meetings_used),
        "meetings_limit": plan.meetings_per_month if plan else 10,
        "minutes_used": round(float(minutes_used), 1),
        "minutes_limit": plan.minutes_per_month if plan else 300,
    }

async def check_user_limits(session, user):
    """Returns (ok, reason)."""
    if getattr(user, "status", "active") == "blocked":
        return False, "blocked"
    if getattr(user, "status", "active") == "deactivated":
        return False, "deactivated"
    u = await user_usage(session, user)
    if u["meetings_used"] >= u["meetings_limit"]:
        return False, f"meetings limit reached ({u['meetings_used']}/{u['meetings_limit']} this month, plan {u['plan']})"
    if u["minutes_used"] >= u["minutes_limit"]:
        return False, f"transcription minutes limit reached ({u['minutes_used']}/{u['minutes_limit']} this month, plan {u['plan']})"
    return True, ""

# Rough public list-price estimates for dashboard only (USD). Gemini free tier = 0.
COST_PER_MINUTE = {"openai": 0.006, "gemini": 0.0, "recall": 0.01}
COST_PER_1K_TOKENS = {"openai": 0.0006, "gemini": 0.0}

def estimate_cost(provider, minutes=0.0, tokens=0):
    return round(COST_PER_MINUTE.get(provider, 0.0) * (minutes or 0)
                 + COST_PER_1K_TOKENS.get(provider, 0.0) * (tokens or 0) / 1000.0, 6)

async def record_usage(session, provider, model="", kind="analysis", minutes=0.0, tokens=0,
                       user_id=None, meeting_id=None):
    row = ApiUsage(provider=provider or "unknown", model=model or "", kind=kind,
                   minutes=float(minutes or 0), tokens=int(tokens or 0),
                   cost_usd=estimate_cost(provider, minutes, tokens),
                   user_id=user_id, meeting_id=meeting_id)
    session.add(row); await session.flush(); return row
