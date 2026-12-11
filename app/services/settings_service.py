"""Persisted bot/system settings (system_settings table), editable in admin panel."""
from sqlalchemy import select
from app.models.entities import SystemSetting

DEFAULT_SETTINGS = {
    "default_language": "ps",
    "auto_translate": "false",
    "summary_interval_minutes": "5",
    "max_meeting_minutes": "180",
    "maintenance_mode": "false",
    "notifications_enabled": "true",
    "retention_days": "90",
    "backup_retention_days": "30",
}

async def get_setting(session, key, default=None):
    row = (await session.execute(select(SystemSetting).where(SystemSetting.key == key))).scalar_one_or_none()
    if row is not None:
        return row.value
    return DEFAULT_SETTINGS.get(key, default)

async def get_all_settings(session) -> dict:
    rows = (await session.execute(select(SystemSetting))).scalars().all()
    out = dict(DEFAULT_SETTINGS)
    out.update({r.key: r.value for r in rows})
    return out

async def set_setting(session, key, value):
    row = (await session.execute(select(SystemSetting).where(SystemSetting.key == key))).scalar_one_or_none()
    if row is None:
        session.add(SystemSetting(key=key, value=str(value)))
    else:
        row.value = str(value)
    await session.flush()

async def seed_defaults(session):
    for k, v in DEFAULT_SETTINGS.items():
        exists = (await session.execute(select(SystemSetting).where(SystemSetting.key == k))).scalar_one_or_none()
        if exists is None:
            session.add(SystemSetting(key=k, value=v))
    await session.flush()

def as_bool(value, default=False):
    if value is None: return default
    return str(value).strip().lower() in ("1", "true", "yes", "on")
