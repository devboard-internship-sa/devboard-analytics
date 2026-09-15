from typing import Generator

import redis

from app.config.settings import settings

redis_pool = redis.ConnectionPool.from_url(settings.REDIS_URL, decode_responses=True)


def get_redis_client() -> Generator[redis.Redis, None, None]:
    """FastAPI dependency yielding a client from the connection pool."""
    client = redis.Redis(connection_pool=redis_pool)
    try:
        yield client
    finally:
        client.close()
