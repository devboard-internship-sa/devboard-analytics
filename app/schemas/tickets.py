import enum
from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class TicketStatus(str, enum.Enum):
    TO_DO = "to_do"
    IN_PROGRESS = "in_progress"
    DONE = "done"


class TicketSnapshotPayloadSchema(BaseModel):
    model_config = ConfigDict(extra="ignore")

    ticket_id: UUID
    ticket_key: str
    project_id: UUID
    team_id: UUID
    parent_id: Optional[UUID] = None
    sprint_id: Optional[UUID] = None
    status: str
    priority: str
    story_points: Optional[int] = None
    assignee_id: Optional[UUID] = None
    created_at: datetime
    last_updated_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None


class TicketSnapshotUpdatePayloadSchema(BaseModel):
    model_config = ConfigDict(extra="ignore")

    parent_id: Optional[UUID] = None
    sprint_id: Optional[UUID] = None
    status: Optional[str] = None
    priority: Optional[str] = None
    story_points: Optional[int] = None
    assignee_id: Optional[UUID] = None
    last_updated_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None


class TicketStatusHistoryPayloadSchema(BaseModel):
    model_config = ConfigDict(extra="ignore")

    ticket_id: UUID
    project_id: UUID
    team_id: UUID
    sprint_id: Optional[UUID] = None
    from_status: Optional[str] = None
    to_status: str
    story_points: Optional[int] = None
    changed_at: datetime


class TicketExternalActivityPayloadSchema(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    project_id: UUID
    team_id: UUID

    source: str
    delivery_id: str

    ticket_key: str
    location: str
    commit_sha: Optional[str] = Field(default=None)
    commit_message: str = Field(validation_alias="message")
    commit_url: str = Field(validation_alias="url")
    occurred_at: datetime = Field(validation_alias="timestamp")
