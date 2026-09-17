from typing import AsyncGenerator

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from app.config.logging import logger
from app.config.settings import settings


class MongoDB:
    client: AsyncIOMotorClient | None = None
    db: AsyncIOMotorDatabase | None = None


mongo_db = MongoDB()


async def init_mongo_indexes(db: AsyncIOMotorDatabase) -> None:
    """Creates required indexes on the raw landing zone events collection."""
    events = db["events"]

    await events.create_index("stream_entry_id", unique=True)

    await events.create_index("team_id")
    await events.create_index("project_id")
    await events.create_index("ticket_ids")
    await events.create_index("ticket_keys")
    await events.create_index("event_type")
    await events.create_index("occurred_at")

    logger.info("MongoDB indexes verified.")


async def connect_to_mongo() -> None:
    """Instantiates the client and verifies connection with a ping."""
    mongo_db.client = AsyncIOMotorClient(
        settings.MONGO_DATABASE_URL,
        maxIdleTimeMS=45000,  
        socketTimeoutMS=20000,
        connectTimeoutMS=20000,
        serverSelectionTimeoutMS=10000,
        retryWrites=True,
        retryReads=True,
    )
    mongo_db.db = mongo_db.client[settings.MONGO_DB_NAME]

    try:
        await mongo_db.client.admin.command("ping")
        logger.info("Connected to MongoDB successfully.")
        await init_mongo_indexes(mongo_db.db)
    except Exception as exc:
        logger.warning(f"Failed to connect to MongoDB: {exc}")
        raise exc


async def close_mongo_connection() -> None:
    """Closes the MongoDB client connection."""
    if mongo_db.client:
        mongo_db.client.close()
        logger.info("MongoDB connection closed.")


async def get_mongo_db() -> AsyncGenerator[AsyncIOMotorDatabase, None]:
    """FastAPI dependecy for injecting the active database instance."""
    if mongo_db.db is None:
        raise RuntimeError("MongoDB is not initialized.")
    yield mongo_db.db
