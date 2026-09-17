from datetime import date

from motor.motor_asyncio import AsyncIOMotorDatabase
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config.logging import logger
from app.infrastructure.mongo.repositories import (
    CheckpointRepository,
    MongoEventsRepository,
)
from app.infrastructure.postgres.repositories import DatabaseMaintenanceRepository
from app.services.daily_rollup_service import DailyRollupService
from app.services.process_event_dispatcher import ProcessEventDispatcher


class RebuildService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        mongo_db: AsyncIOMotorDatabase,
        batch_size: int = 500,
    ):
        self.session_factory = session_factory
        self.mongo_db = mongo_db
        self.checkpoint_repo = CheckpointRepository(mongo_db)
        self.events_repo = MongoEventsRepository(mongo_db)
        self.batch_size = batch_size

    async def truncate_database(self) -> None:
        """Truncates PostgreSQL tables."""
        logger.info("Truncating PostgreSQL computed tables...")

        async with self.session_factory() as session:
            async with session.begin():
                maintenance_repo = DatabaseMaintenanceRepository(session)
                await maintenance_repo.truncate_all_computed_tables()

        logger.info("PostgreSQL tables truncated successfully.")

    async def reset_checkpoint(self) -> None:
        """Clears MongoDB checkpoint entry."""
        logger.info("Resetting MongoDB checkpoint...")
        await self.checkpoint_repo.reset_checkpoint()
        logger.info("MongoDB checkpoint reset.")

    async def replay_all_events(self) -> int:
        """Replays all landing zone events from the beginning."""
        logger.info("Starting replay from MongoDB...")
        last_processed_id = None
        total_replayed = 0
        distinct_dates = set()

        while True:
            events = await self.events_repo.get_events(
                last_processed_id, self.batch_size
            )
            if not events:
                break

            async with self.session_factory() as session:
                async with session.begin():
                    dispatcher = ProcessEventDispatcher(session)
                    for event in events:
                        await dispatcher.process_event(event)
                        occurred = event.get("occurred_at")
                        if occurred:
                            distinct_dates.add(occurred.date())

            last_processed_id = events[-1]["_id"]
            await self.checkpoint_repo.update_checkpoint(last_processed_id)

            total_replayed += len(events)
            logger.info(f"Replayed {total_replayed} events so far...")

        logger.info("Rebuilding daily snapshots for observed dates...")
        async with self.session_factory() as session:
            async with session.begin():
                rollup_service = DailyRollupService(session)
                for target_date in sorted(distinct_dates):
                    await rollup_service.run_daily_rollup(target_date)

        logger.info(f"Full replay complete! Replayed: {total_replayed} events.")
        return total_replayed

    async def run_full_rebuild(self) -> int:
        """Full coordination: truncate, reset checkpoint, replay stream."""
        await self.truncate_database()
        await self.reset_checkpoint()
        return await self.replay_all_events()
