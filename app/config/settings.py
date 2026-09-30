import os
import socket
import uuid

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.config.logging import logger


def generate_unique_consumer_name(prefix: str = "worker") -> str:
    hostname = os.getenv("HOSTNAME") or socket.gethostname() or "instance"
    pid = os.getpid()
    unique_suffix = uuid.uuid4().hex[:8]
    return f"{prefix}-{hostname}-{pid}-{unique_suffix}"


class Settings(BaseSettings):
    INTERNAL_SERVICE_SECRET: SecretStr = Field(..., min_length=32)

    POSTGRES_DATABASE_URL: str
    SQL_ECHO: bool = Field(default=False)

    MONGO_DATABASE_URL: str
    MONGO_DB_NAME: str

    # --- STREAM NAME ---
    REDIS_URL: str
    STREAM_EVENTS_CORE: str = "stream:events:core"
    ANALYTICS_GROUP_NAME: str = "analytics-ingest-group"
    CONSUMER_NAME: str = Field(default_factory=generate_unique_consumer_name)

    DEVBOARD_ISSUE_TRACKER_URL: str

    GEMINI_API_KEY: SecretStr

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


try:
    settings = Settings()
except Exception as e:
    logger.exception(e)
    raise SystemExit(1)
