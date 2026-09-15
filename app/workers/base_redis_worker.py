import time
from abc import abstractmethod
from typing import Any, Dict

from redis.exceptions import ConnectionError, RedisError, TimeoutError

from app.config.logging import logger
from app.infrastructure.redis.client import RedisService


class BaseRedisStreamWorker:
    def __init__(self, redis_service: RedisService):
        self.redis_service = redis_service
        self.is_running = False

    def _ensure_group_exists(self, stream_name: str, group_name: str) -> bool:
        """Attempts to initialize consumer group, retrying on connection drops."""
        while self.is_running:
            try:
                self.redis_service.create_group(
                    stream_name=stream_name, group_name=group_name
                )
                return True
            except (ConnectionError, TimeoutError) as err:
                logger.warning(
                    f"Unable to connect to Redis to create group '{group_name}': {err}. Retrying in 5s..."
                )
                time.sleep(5.0)
            except RedisError as err:
                logger.error(
                    f"Non-recoverable error initializing consumer group '{group_name}': {err}",
                    exc_info=True,
                )
                self.is_running = False
                raise
        return False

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

        if not self._ensure_group_exists(stream_name, group_name):
            return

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

            except (ConnectionError, TimeoutError) as err:
                logger.error(
                    f"Redis connection error in worker loop: {err}. Retrying in 5s..."
                )
                time.sleep(5.0)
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
