import asyncio

from app.config.logging import logger
from app.infrastructure.mongo.connection import (
    close_mongo_connection,
    connect_to_mongo,
    mongo_db,
)
from app.infrastructure.postgres.connection import (
    AsyncSessionLocal,
    close_postgres_connection,
)
from app.services.rebuild_service import RebuildService


async def main():
    await connect_to_mongo()
    if mongo_db.db is None:
        raise RuntimeError("Failed to connect to MongoDB")

    service = RebuildService(
        session_factory=AsyncSessionLocal,
        mongo_db=mongo_db.db,
    )
    await service.run_full_rebuild()


if __name__ == "__main__":
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(main())
    except KeyboardInterrupt:
        logger.warning("Rebuild aborted by user.")
    finally:
        loop.run_until_complete(close_mongo_connection())
        loop.run_until_complete(close_postgres_connection())
        loop.close()
