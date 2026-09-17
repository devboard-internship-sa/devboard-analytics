import asyncio

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.config.logging import logger
from app.infrastructure.postgres.connection import (
    AsyncSessionLocal,
    close_postgres_connection,
)
from app.services.daily_rollup_service import DailyRollupService


async def execute_daily_rollup() -> None:
    """Executes the daily rollup within an isolated async session transaction."""
    logger.info("Executing scheduled daily rollup job...")
    try:
        async with AsyncSessionLocal() as session:
            async with session.begin():
                service = DailyRollupService(session)
                processed = await service.run_daily_rollup()
                logger.info(
                    f"Daily rollup completed successfully: {processed} projects processed."
                )
    except Exception as err:
        logger.error(f"Error during scheduled daily rollup: {err}", exc_info=True)


async def start_scheduler() -> None:
    scheduler = AsyncIOScheduler()

    # Schedules the job every day at 23:59 UTC
    # Use: next_run_time=datetime.now(timezone.utc) so it runs immediately upon startup
    scheduler.add_job(
        execute_daily_rollup,
        trigger=CronTrigger(hour=23, minute=59, timezone="UTC"),
        id="daily_project_rollup",
        name="Daily project snapshot rollup",
        replace_existing=True,
        misfire_grace_time=3600,
    )

    scheduler.start()
    logger.info("APScheduler initialized. Waiting for scheduled triggers...")

    # Keep worker alive until interrupted
    try:
        while True:
            await asyncio.sleep(3600)
    except (asyncio.CancelledError, KeyboardInterrupt):
        logger.info("Shutting down scheduler worker...")
        scheduler.shutdown(wait=False)


if __name__ == "__main__":
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    try:
        loop.run_until_complete(start_scheduler())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Scheduler process terminated.")
    finally:
        loop.run_until_complete(close_postgres_connection())
        loop.close()
