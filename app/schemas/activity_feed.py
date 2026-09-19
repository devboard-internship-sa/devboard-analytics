import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class ActivityFeedItem(BaseModel):
    id: str
    event_type: str
    actor_id: Optional[str] = None
    title: str
    body: str
    ticket_ids: List[str] = Field(default_factory=list)
    ticket_keys: List[str] = Field(default_factory=list)
    occurred_at: datetime
    payload: Optional[Dict[str, Any]] = None


class PaginatedActivityFeedResponse(BaseModel):
    project_id: uuid.UUID
    total: int
    limit: int
    skip: int
    items: List[ActivityFeedItem]


class TicketExternalPayloadSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    source: str
    location: str
    commit_sha: Optional[str] = None
    commit_message: Optional[str] = None


class TicketActivityItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    event_type: str
    actor_id: Optional[str] = None
    title: str
    body: str
    occurred_at: datetime
    external_url: Optional[str] = None
    payload: Optional[Dict[str, Any]] = None


class PaginatedTicketActivityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    ticket_id: uuid.UUID
    ticket_key: str
    total: int
    limit: int
    skip: int
    items: List[TicketActivityItem]
