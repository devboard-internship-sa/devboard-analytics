from datetime import date
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class UserActivityRecordSchema(BaseModel):
    model_config = ConfigDict(extra="ignore")

    user_id: UUID
    project_id: UUID
    team_id: UUID
    activity_date: date

    tickets_created: int = Field(default=0, ge=0)
    tickets_completed: int = Field(default=0, ge=0)
    comments_added: int = Field(default=0, ge=0)
    story_points_completed: int = Field(default=0, ge=0)
