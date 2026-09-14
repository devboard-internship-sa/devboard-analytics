import time
from abc import abstractmethod
from typing import Any, Dict

from redis import RedisError

from app.config.logging import logger
from app.infrastructure.redis.client import RedisService


class BaseRedisStreamWorker:
    def __init__(self, redis_service: RedisService):
        self.redis_service = redis_service
        self.is_running = False

    def run(
        self,
        stream_name: str,
        group_name: str,
        consumer_name: str,
    ):
        """Starts the infinite consumer loop."""
        self.is_running = True
        logger.info(
            f"Worker started. Listening to stream '{stream_name}' as group '{group_name}'..."
        )

        try:
            self.redis_service.create_group(
                stream_name=stream_name, group_name=group_name
            )
        except RedisError as err:
            logger.warning(
                f"Error initializing consumer group '{group_name}' on stream"
                f" '{stream_name}': {err}",
                exc_info=True,
            )
            self.is_running = False
            raise

        while self.is_running:
            try:
                # Recover stale messages from crashed workers (idle > 60s)
                stale_messages = self.redis_service.autoclaim(
                    stream_name=stream_name,
                    group_name=group_name,
                    consumer_name=consumer_name,
                    min_idle_ms=60000,
                    count=10,
                )

                for message_id, raw_data in stale_messages:
                    logger.info(f"Processing reclaimed stale message {message_id}")
                    self._process_message(stream_name, group_name, message_id, raw_data)

                # Read new unconsumed messages from the stream
                messages = self.redis_service.read_group(
                    stream_name=stream_name,
                    group_name=group_name,
                    consumer_name=consumer_name,
                )

                if not messages:
                    continue

                for message_id, raw_data in messages:
                    self._process_message(stream_name, group_name, message_id, raw_data)

            except Exception as err:
                logger.error(f"Error in sync consumer loop: {err}", exc_info=True)
                time.sleep(1.0)

    @abstractmethod
    def _process_message(
        self,
        stream_name: str,
        group_name: str,
        message_id: str,
        raw_data: Dict[str, Any],
    ):
        """Must be implemented by subclasses unless a handler is passed to run()."""
        raise NotImplementedError

    def stop(self):
        """Signal the worker loop to stop."""
        self.is_running = False
