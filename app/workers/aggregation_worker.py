import asyncio
from typing import Any, Dict

from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo.errors import AutoReconnect, NetworkTimeout
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config.logging import logger
from app.infrastructure.mongo.connection import (
    close_mongo_connection,
    connect_to_mongo,
    mongo_db,
)
from app.infrastructure.mongo.repositories import (
    CheckpointRepository,
    MongoEventsRepository,
)
from app.infrastructure.postgres.connection import (
    AsyncSessionLocal,
    close_postgres_connection,
)
from app.services.process_event_dispatcher import ProcessEventDispatcher


class AggregationWorker:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        mongo_db: AsyncIOMotorDatabase,
        batch_size: int = 100,
        poll_interval: float = 2.0,
    ):
        self.session_factory = session_factory

        self.mongo_db = mongo_db
        self.checkpoint_repo = CheckpointRepository(mongo_db)
        self.events_repo = MongoEventsRepository(mongo_db)

        self.poll_interval = poll_interval
        self.batch_size = batch_size

        self.is_running = False

    async def run(self):
        """Starts the asynchronous consumer loop."""
        self.is_running = True
        logger.info("Starting Postgres Aggregation Worker loop...")

        last_processed_id = await self.checkpoint_repo.get_last_processed_id()
        if last_processed_id:
            logger.info(f"Resuming aggregation from MongoDB _id: {last_processed_id}")
        else:
            logger.info(
                "No existing checkpoint found. Starting from beginning of MongoDB events."
            )

        while self.is_running:
            try:
                events = await self.events_repo.get_events(
                    last_processed_id, self.batch_size
                )

                if not events:
                    await asyncio.sleep(self.poll_interval)
                    continue

                logger.info(f"Processing batch of {len(events)} events...")

                async with self.session_factory() as session:
                    async with session.begin():
                        for event in events:
                            await self.process_event(session, event)

                last_processed_id = events[-1]["_id"]
                await self.checkpoint_repo.update_checkpoint(last_processed_id)
                logger.info(f"Advanced checkpoint to _id: {last_processed_id}")

            except (AutoReconnect, NetworkTimeout) as net_err:
                logger.warning(
                    f"Transient Mongo network reset ({net_err}). Re-establishing connection in {self.poll_interval}s..."
                )
                await asyncio.sleep(self.poll_interval)

            except Exception as err:
                logger.error(f"Error in aggregation worker loop: {err}", exc_info=True)
                await asyncio.sleep(self.poll_interval)

    async def process_event(self, session: AsyncSession, event: Dict[str, Any]) -> None:
        """Insert events into postgres tables"""
        process_event_dispatcher = ProcessEventDispatcher(session)
        await process_event_dispatcher.process_event(event)

    async def stop(self):
        """Signal the worker loop to stop."""
        self.is_running = False


if __name__ == "__main__":
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    loop.run_until_complete(connect_to_mongo())

    if mongo_db.db is None:
        raise RuntimeError("Failed to connect to MongoDB")

    worker = AggregationWorker(session_factory=AsyncSessionLocal, mongo_db=mongo_db.db)

    try:
        loop.run_until_complete(worker.run())
    except KeyboardInterrupt:
        logger.info("Stopping aggregation worker...")
    finally:
        loop.run_until_complete(worker.stop())
        loop.run_until_complete(close_mongo_connection())
        loop.run_until_complete(close_postgres_connection())
        loop.close()
