import uuid
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.config.internal import verify_internal_service_key
from app.infrastructure.postgres.connection import get_postgres_db
from app.schemas import (
    BurndownReportResponse,
    DailyProjectSummaryItemSchema,
    UserActivityReportResponse,
)
from app.schemas.reports import PaginatedVelocityReportResponse
from app.services.reports_service import ReportsService

router = APIRouter(
    prefix="/api/reports",
    tags=["Reports"],
    dependencies=[Depends(verify_internal_service_key)],
)


@router.get("/velocity/", response_model=PaginatedVelocityReportResponse)
async def get_velocity_report(
    project_id: uuid.UUID = Query(...),
    sprint_id: Optional[uuid.UUID] = Query(None),
    limit: int = Query(10, ge=1, le=50),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_postgres_db),
) -> PaginatedVelocityReportResponse:
    """
    Returns completed story points per sprint for velocity tracking.
    Fetches a single sprint (computed live if active) or paginated completed sprints.
    """
    service = ReportsService(db)
    items, total = await service.get_velocity_report(
        project_id=project_id,
        sprint_id=sprint_id,
        limit=limit,
        offset=offset,
    )
    return PaginatedVelocityReportResponse(
        items=items, total=total, limit=limit, offset=offset
    )


@router.get("/project-summary/", response_model=List[DailyProjectSummaryItemSchema])
async def get_daily_project_summary(
    project_id: uuid.UUID = Query(...),
    db: AsyncSession = Depends(get_postgres_db),
) -> List[DailyProjectSummaryItemSchema]:
    """
    Returns the current ticket count by status and recent points completed for the project
    for the last 7 days.
    """
    service = ReportsService(db)
    return await service.get_project_summary_report(project_id)


@router.get("/activity/", response_model=UserActivityReportResponse)
async def get_user_activity_report(
    project_id: uuid.UUID = Query(...),
    user_id: Optional[uuid.UUID] = Query(None),
    since: Optional[date] = Query(None),
    until: Optional[date] = Query(None),
    db: AsyncSession = Depends(get_postgres_db),
) -> UserActivityReportResponse:
    """Fetches user activity totals over a date range with optional daily trend charts.
    If user_id is omited it returns the users activity for the project.
    If date range is omited, it fetches the last 30 days."""
    service = ReportsService(db)
    return await service.get_activity_report(project_id, user_id, since, until)


@router.get("/burndown/", response_model=BurndownReportResponse)
async def get_burndown_report(
    project_id: uuid.UUID = Query(...),
    sprint_id: uuid.UUID = Query(...),
    db: AsyncSession = Depends(get_postgres_db),
):
    """
    Computes daily burndown time-series including actual remaining points
    and linear ideal burndown slope for a specific sprint.
    """
    service = ReportsService(db)
    return await service.get_burndown_report(project_id, sprint_id)
