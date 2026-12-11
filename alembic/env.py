import asyncio, os
from logging.config import fileConfig
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import async_engine_from_config
from alembic import context
from app.models.entities import Base
from app.core.config import get_settings

config = context.config
if config.config_file_name: fileConfig(config.config_file_name)
target_metadata = Base.metadata

def get_url():
    return get_settings().database_url

def run_migrations_offline():
    context.configure(url=get_url(), target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction(): context.run_migrations()

def do_run(connection):
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction(): context.run_migrations()

async def run_migrations_online():
    cfg = config.get_section(config.config_ini_section, {})
    cfg["sqlalchemy.url"] = get_url()
    connect_args = {"ssl": True} if get_settings().database_ssl else {}
    engine = async_engine_from_config(cfg, prefix="sqlalchemy.", poolclass=pool.NullPool,
                                      connect_args=connect_args)
    async with engine.connect() as conn:
        await conn.run_sync(do_run)
    await engine.dispose()

if context.is_offline_mode(): run_migrations_offline()
else: asyncio.run(run_migrations_online())
