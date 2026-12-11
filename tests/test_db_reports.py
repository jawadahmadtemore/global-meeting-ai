import os, sys, types
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pytest
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from app.models.entities import Base
from app.db import repositories as repo
from app.reports.export import export_pdf, export_docx, export_txt

@pytest.mark.asyncio
async def test_db_crud_and_reports():
    eng = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with eng.begin() as c: await c.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(eng, expire_on_commit=False)
    tg = types.SimpleNamespace(id=42, username="testuser", first_name="Test")
    async with maker() as s:
        u = await repo.get_or_create_user(s, tg)
        m = await repo.create_meeting(s, u, "zoom", "https://zoom.us/j/1", "Test", True, "ps")
        await repo.add_segment(s, m.id, "Ali", "Salam, decision is Friday.", 0, 5, "ps")
        await repo.save_summary(s, m.id, "final", "ps", {"summary":"Summary","decisions":["Friday"],"tasks":[{"task":"Send file","owner":"Ali","deadline":"Friday"}],"questions":[],"key_points":["K"]})
        await s.commit()
        full = await repo.get_meeting(s, m.id, u.id)
        assert full.title=="Test" and len(full.segments)==1 and len(full.action_items)==1
        assert b"Summary" in export_txt(full, full.summaries[-1])
        assert export_pdf(full, full.summaries[-1])[:4]==b"%PDF"
        assert export_docx(full, full.summaries[-1])[:2]==b"PK"
        assert len(await repo.list_meetings(s, u.id, 10, "Test"))==1
        assert await repo.delete_meeting(s, m.id, u.id) is True
        await s.commit()
        assert await repo.get_meeting(s, m.id, u.id) is None
    await eng.dispose()
