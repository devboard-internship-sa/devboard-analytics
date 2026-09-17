import uuid
from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class DailyProjectSnapshotSchema(BaseModel):
    model_config = ConfigDict(extra="ignore")

    project_id: uuid.UUID
    team_id: uuid.UUID
    snapshot_date: date
    todo_count: int = Field(default=0, ge=0)
    in_progress_count: int = Field(default=0, ge=0)
    done_count: int = Field(default=0, ge=0)
    points_completed: int = Field(default=0, ge=0)
    total_points: int = Field(default=0, ge=0)
