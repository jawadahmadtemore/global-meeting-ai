from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from app.core.config import get_settings
from app.models.entities import Base

_engine = None; _maker = None
def get_engine():
    global _engine, _maker
    if _engine is None:
        s = get_settings()
        kw = {"echo": False, "pool_pre_ping": True}
        if s.database_ssl and s.database_url.startswith("postgresql"):
            kw["connect_args"] = {"ssl": True}
        if s.database_url.startswith("sqlite"):
            kw.pop("pool_pre_ping")
        _engine = create_async_engine(s.database_url, **kw)
        _maker = async_sessionmaker(_engine, class_=AsyncSession, expire_on_commit=False)
    return _engine

def session_maker():
    get_engine(); return _maker

async def init_db():
    eng = get_engine()
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

async def check_db() -> bool:
    from sqlalchemy import text
    try:
        async with session_maker()() as s:
            await s.execute(text("SELECT 1")); return True
    except Exception:
        return False
