"""JSON backup/restore of all DB tables.

This is an application-level export (portable SQLite/Postgres). For large
production Postgres databases also use pg_dump — see README. Restore replaces
table contents; admin UI requires super_admin + typed confirmation.
Admin password hashes are included so logins survive restore: treat backup
files as secrets.
"""
import json
from datetime import datetime, timezone
from sqlalchemy import select, delete
from app.models.entities import Base

def _ser(v):
    if isinstance(v, datetime): return {"__dt__": v.isoformat()}
    return v

def _deser(v):
    if isinstance(v, dict) and "__dt__" in v:
        try: return datetime.fromisoformat(v["__dt__"])
        except Exception: return None
    return v

async def export_backup(session) -> dict:
    data = {"format": "global-meeting-ai-backup-v2",
            "exported_at": datetime.now(timezone.utc).isoformat(), "tables": {}}
    for table in Base.metadata.sorted_tables:
        rows = (await session.execute(select(table))).mappings().all()
        data["tables"][table.name] = [{k: _ser(v) for k, v in dict(r).items()} for r in rows]
    return data

async def import_backup(session, data: dict) -> dict:
    if not isinstance(data, dict) or data.get("format") != "global-meeting-ai-backup-v2":
        raise ValueError("Invalid backup format")
    tables = data.get("tables", {})
    counts = {}
    # delete child-first, insert parent-first
    for table in reversed(Base.metadata.sorted_tables):
        if table.name in tables:
            await session.execute(delete(table))
    await session.flush()
    for table in Base.metadata.sorted_tables:
        rows = tables.get(table.name, [])
        cols = set(table.columns.keys())
        clean = [{k: _deser(v) for k, v in r.items() if k in cols} for r in rows]
        if clean:
            await session.execute(table.insert(), clean)
        counts[table.name] = len(clean)
    await session.flush()
    return counts

def backup_to_bytes(data: dict) -> bytes:
    return json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8")
