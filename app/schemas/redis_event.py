import json
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator


class RedisStreamEvent(BaseModel):
    id: uuid.UUID
    event_type: str
    source: str
    occurred_at: datetime
    team_id: Optional[uuid.UUID] = None
    project_id: Optional[uuid.UUID] = None
    actor_id: Optional[uuid.UUID] = None
    recipient_ids: List[uuid.UUID] = Field(default_factory=list)
    payload: Dict[str, Any]

    @field_validator("recipient_ids", mode="before")
    @classmethod
    def parse_recipient_ids(cls, v: Any) -> List[Any]:
        if isinstance(v, str):
            try:
                parsed = json.loads(v)
                return parsed if isinstance(parsed, list) else []
            except Exception:
                return []
        if v is None:
            return []
        return v

    @field_validator("team_id", "project_id", "actor_id", mode="before")
    @classmethod
    def empty_str_to_none(cls, v: Any) -> Optional[Any]:
        if v == "" or v is None:
            return None
        return v

    @field_validator("payload", mode="before")
    @classmethod
    def parse_payload(cls, v: Any) -> Dict[str, Any]:
        if isinstance(v, str):
            try:
                parsed = json.loads(v)
                return parsed if isinstance(parsed, dict) else {}
            except Exception:
                return {}
        return v or {}
