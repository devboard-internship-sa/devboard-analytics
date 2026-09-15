import asyncio
from datetime import datetime, timezone
from typing import Any, Dict

import redis
from pymongo.errors import DuplicateKeyError

from app.config.logging import logger
from app.config.settings import settings
from app.infrastructure.mongo.connection import (
    close_mongo_connection,
    connect_to_mongo,
    mongo_db,
)
from app.infrastructure.mongo.repositories.events_repository import MongoEventsRepository
from app.workers.base_redis_worker import BaseRedisStreamWorker
from app.infrastructure.redis.client import RedisService
from app.schemas.mongo_event import MongoEventDocument
from app.schemas.redis_event import RedisStreamEvent
from app.services.event_parser import extract_ticket_identifiers


class AnalyticsIngestWorker(BaseRedisStreamWorker):
    def __init__(
        self,
        redis_service: RedisService,
        mongo_repo: MongoEventsRepository,
        loop: asyncio.AbstractEventLoop,
    ):
        super().__init__(redis_service=redis_service)
        self.mongo_repo = mongo_repo
        self.loop = loop

    def run(self):
        """Runs the worker using settings defaults."""
        super().run(
            stream_name=settings.STREAM_EVENTS_CORE,
            group_name=settings.ANALYTICS_GROUP_NAME,
            consumer_name=settings.CONSUMER_NAME,
        )

    def _process_message(
        self,
        stream_name: str,
        group_name: str,
        message_id: str,
        raw_data: Dict[str, Any],
    ):
        """Validates payload, normalizes ticket keys/ids, inserts to Mongo, and ACKs."""
        try:
            event = RedisStreamEvent.model_validate(raw_data)

            ticket_ids, ticket_keys = extract_ticket_identifiers(event.payload)

            mongo_doc = MongoEventDocument(
                stream_entry_id=message_id,
                event_type=event.event_type,
                source=event.source,
                team_id=str(event.team_id) if event.team_id else None,
                project_id=str(event.project_id) if event.project_id else None,
                actor_id=str(event.actor_id) if event.actor_id else None,
                recipient_ids=[str(rid) for rid in event.recipient_ids],
                ticket_ids=ticket_ids,
                ticket_keys=ticket_keys,
                occurred_at=event.occurred_at,
                received_at=datetime.now(timezone.utc),
                payload=event.payload,
            )

            try:
                result = self.loop.run_until_complete(
                    self.mongo_repo.insert_event(mongo_doc)
                )

                if not result.acknowledged:
                    logger.warning(f"Mongo insert not acknowledged for {message_id}")
                    return

            except DuplicateKeyError:
                logger.info(
                    f"Message {message_id} already exists in Mongo. Skipping insertion."
                )

            self.redis_service.ack(stream_name, group_name, message_id)
            logger.info(
                f"Successfully ingested event {message_id} ({event.event_type})"
            )

        except Exception as err:
            logger.error(
                f"Error processing message {message_id}: {err}",
                exc_info=True,
            )


if __name__ == "__main__":
    redis_pool = redis.ConnectionPool.from_url(
        settings.REDIS_URL,
        decode_responses=True,
        health_check_interval=30,
        retry_on_timeout=True,
        socket_connect_timeout=5.0,
    )
    redis_client = redis.Redis(connection_pool=redis_pool)
    redis_service = RedisService(redis_client=redis_client)

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    loop.run_until_complete(connect_to_mongo())

    if mongo_db.db is None:
        raise RuntimeError("MongoDB failed to initialize.")

    mongo_repo = MongoEventsRepository(db=mongo_db.db)
    worker = AnalyticsIngestWorker(
        redis_service=redis_service, mongo_repo=mongo_repo, loop=loop
    )

    logger.info("Starting Analytics Ingest Worker CLI...")
    try:
        worker.run()
    except KeyboardInterrupt:
        worker.stop()
        loop.run_until_complete(close_mongo_connection())
        loop.close()
        logger.info("Analytics Ingest worker stopped.")
