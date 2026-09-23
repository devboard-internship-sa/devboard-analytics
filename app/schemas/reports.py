import uuid
from datetime import date
from typing import List, Optional

from pydantic import BaseModel, ConfigDict


class SprintVelocityItemSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    sprint_id: uuid.UUID
    sprint_name: str
    completed_points: int


class PaginatedVelocityReportResponse(BaseModel):
    items: List[SprintVelocityItemSchema]
    total: int
    limit: int
    offset: int


class DailyProjectSummaryItemSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    todo_count: int
    in_progress_count: int
    done_count: int
    points_completed: int
    snapshot_date: date


# --- USER ACTIVITY REPORT ---


class DailyUserActivityItem(BaseModel):
    date: date
    tickets_created: int
    tickets_completed: int
    comments_added: int


class UserActivityTotals(BaseModel):
    user_id: uuid.UUID
    tickets_created: int
    tickets_completed: int
    comments_added: int
    daily_breakdown: Optional[List[DailyUserActivityItem]] = None


class UserActivityReportResponse(BaseModel):
    project_id: uuid.UUID
    since: date
    until: date
    users: List[UserActivityTotals]


# --- BURNDOWN REPORT ---


class BurndownPointSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    date: date
    remaining_points: Optional[int] = None
    ideal_points: float


class BurndownReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    project_id: uuid.UUID
    sprint_id: uuid.UUID
    sprint_name: str
    status: str
    total_points: int
    start_date: date
    end_date: date
    data: List[BurndownPointSchema]
