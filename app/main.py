import asyncio, logging, os, subprocess, sys
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db.session import init_db
from app.services.orchestrator import set_bot
from app.services.tasks import polling_loop, retention_loop, schedule_loop, reminder_loop

log = logging.getLogger(__name__)

async def run_bot():
    from aiogram import Bot, Dispatcher
    from aiogram.fsm.storage.memory import MemoryStorage
    from app.bot.handlers.main import router
    s = get_settings()
    if not s.telegram_bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not set. Create a bot with @BotFather and set the env var.")
    bot = Bot(s.telegram_bot_token); set_bot(bot)
    dp = Dispatcher(storage=MemoryStorage()); dp.include_router(router)
    await bot.delete_webhook(drop_pending_updates=True)
    log.info("Telegram bot polling started")
    await dp.start_polling(bot)

async def run_api():
    import uvicorn
    from app.api import app
    s = get_settings()
    config = uvicorn.Config(app, host=s.host, port=int(os.environ.get("PORT", s.port)), log_level=s.log_level.lower())
    await uvicorn.Server(config).serve()

async def amain():
    s = get_settings(); setup_logging(s.log_level)
    log.info("GLOBAL MEETING AI starting mode=%s env=%s config=%s", s.run_mode, s.environment, s.config_status())
    if s.run_migrations:
        log.info("Running alembic upgrade head")
        # Fail loudly: a broken migration must stop startup, never be swallowed.
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    await init_db()
    from app.db.session import session_maker
    from app.services.limits import seed_plans
    from app.services.settings_service import seed_defaults
    async with session_maker()() as _s:
        await seed_plans(_s); await seed_defaults(_s); await _s.commit()
    if s.run_mode in ("bot", "combined"):
        log.warning("Telegram POLLING active in this process (RUN_MODE=%s). "
                    "Never run a second polling instance with the same bot token.", s.run_mode)
    tasks = [asyncio.create_task(retention_loop()), asyncio.create_task(reminder_loop())]
    if s.run_mode in ("bot", "combined"):
        tasks.append(asyncio.create_task(polling_loop()))
        tasks.append(asyncio.create_task(schedule_loop()))
        tasks.append(asyncio.create_task(run_bot()))
    if s.run_mode in ("api", "combined"):
        tasks.append(asyncio.create_task(run_api()))
    done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_EXCEPTION)
    for t in pending: t.cancel()
    for t in done:
        if t.exception(): raise t.exception()

def main():
    asyncio.run(amain())

if __name__ == "__main__":
    main()
