import asyncio, json
import pytest
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from app.models.entities import Base, User, Meeting
from app.services.settings_service import get_setting, set_setting, seed_defaults, as_bool
from app.services.limits import seed_plans, check_user_limits, user_usage, estimate_cost, record_usage
from app.services.backup import export_backup, import_backup
from app.services.ai.analysis import parse_analysis_json
from app.core.config import Settings

def run(coro): return asyncio.run(coro)

async def make_session():
    eng = create_async_engine("sqlite+aiosqlite://")
    async with eng.begin() as c: await c.run_sync(Base.metadata.create_all)
    return async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

def test_settings_persistence():
    async def go():
        maker = await make_session()
        async with maker() as s:
            await seed_defaults(s); await s.commit()
            assert await get_setting(s, "maintenance_mode") == "false"
            await set_setting(s, "maintenance_mode", "true"); await s.commit()
            assert as_bool(await get_setting(s, "maintenance_mode")) is True
    run(go())

def test_plan_limits_blocked_and_meetings():
    async def go():
        maker = await make_session()
        async with maker() as s:
            await seed_plans(s)
            u = User(telegram_id=1, first_name="T"); s.add(u); await s.flush()
            ok, _ = await check_user_limits(s, u); assert ok
            for i in range(10):
                s.add(Meeting(user_id=u.id, platform="zoom", title=f"m{i}"))
            await s.commit()
            ok, reason = await check_user_limits(s, u)
            assert not ok and "limit" in reason
            usage = await user_usage(s, u)
            assert usage["plan"] == "free" and usage["meetings_used"] == 10
            u.status = "blocked"; await s.commit()
            ok, reason = await check_user_limits(s, u)
            assert not ok and reason == "blocked"
    run(go())

def test_usage_cost_estimates():
    assert estimate_cost("gemini", minutes=60, tokens=100000) == 0.0
    assert estimate_cost("openai", minutes=10) == pytest.approx(0.06)

def test_backup_roundtrip():
    async def go():
        maker = await make_session()
        async with maker() as s:
            await seed_plans(s); await seed_defaults(s)
            u = User(telegram_id=42, first_name="Backup User"); s.add(u); await s.flush()
            s.add(Meeting(user_id=u.id, platform="meet", title="Keep me"))
            await record_usage(s, "gemini", "gemini-2.0-flash", minutes=5, user_id=u.id)
            await s.commit()
            data = await export_backup(s)
            assert data["tables"]["users"][0]["telegram_id"] == 42
            # wipe + restore
            from sqlalchemy import delete
            await s.execute(delete(Meeting)); await s.execute(delete(User)); await s.commit()
            counts = await import_backup(s, json.loads(json.dumps(data))); await s.commit()
            assert counts["users"] == 1 and counts["meetings"] == 1
            from sqlalchemy import select
            restored = (await s.execute(select(User))).scalar_one()
            assert restored.first_name == "Backup User"
    run(go())

def test_backup_rejects_bad_format():
    async def go():
        maker = await make_session()
        async with maker() as s:
            with pytest.raises(ValueError):
                await import_backup(s, {"format": "nope"})
    run(go())

def test_analysis_extended_fields():
    raw = json.dumps({"summary": "s", "executive_summary": "es", "decisions": ["d"],
                      "tasks": [{"task": "t", "owner": "o", "deadline": "2026-12-20"}],
                      "questions": [], "key_points": [], "risks": ["r"],
                      "unresolved_issues": ["u"], "follow_up": ["f"],
                      "qa": [{"question": "q", "answer": "a"}]})
    out = parse_analysis_json(raw)
    assert out["executive_summary"] == "es" and out["risks"] == ["r"]
    assert out["qa"][0]["answer"] == "a" and out["follow_up"] == ["f"]

def test_config_validation():
    with pytest.raises(Exception):
        Settings(run_mode="bogus")
    with pytest.raises(Exception):
        Settings(environment="production", admin_initial_password="short")
    assert Settings(run_mode="api").run_mode == "api"

def test_docx_rtl_and_extra_sections():
    from types import SimpleNamespace
    from app.reports.export import export_docx, build_report_text
    summary = SimpleNamespace(content="لنډیز", key_points_json="[]", decisions_json="[]",
                              questions_json="[]", extra_json=json.dumps(
                                  {"executive_summary": "exec", "risks": ["خطر"], "qa": []}))
    meeting = SimpleNamespace(id=1, title="غونډه", platform="zoom", status="done",
                              created_at="2026-12-11", language="ps", detected_language="ps",
                              segments=[], action_items=[])
    text = build_report_text(meeting, summary)
    assert "EXECUTIVE SUMMARY" in text and "RISKS" in text
    assert export_docx(meeting, summary)[:2] == b"PK"
