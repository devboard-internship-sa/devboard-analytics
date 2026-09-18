import enum
from datetime import date, datetime
from typing import Optional
from uuid import UUID

from pydantic import AliasChoices, BaseModel, ConfigDict, Field


class SprintStatus(str, enum.Enum):
    PLANNED = "planned"
    ACTIVE = "active"
    COMPLETED = "completed"


class SprintSnapshotRecordSchema(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    sprint_id: UUID
    project_id: UUID
    team_id: UUID  #

    name: str = Field(validation_alias=AliasChoices("sprint_name", "name"))
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    status: str

    committed_points: int = Field(default=0, ge=0)
    completed_points: int = Field(default=0, ge=0)

    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None  #


class SprintSnapshotUpdateSchema(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    name: str = Field(validation_alias=AliasChoices("sprint_name", "name"))
    status: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None

    committed_points: Optional[int] = Field(default=None, ge=0)
    completed_points: Optional[int] = Field(default=None, ge=0)

    updated_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None
