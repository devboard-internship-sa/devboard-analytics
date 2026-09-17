import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.config.internal import verify_internal_service_key
from app.infrastructure.postgres.connection import get_postgres_db
from app.schemas import SprintVelocityItemSchema
from app.services.reports_service import ReportsService

router = APIRouter(
    prefix="/api/reports",
    tags=["Reports"],
    # dependencies=[Depends(verify_internal_service_key)],
)


@router.get("/velocity/", response_model=List[SprintVelocityItemSchema])
async def get_velocity_report(
    project_id: uuid.UUID = Query(),
    sprint_id: Optional[uuid.UUID] = Query(None),
    limit: int = Query(10, ge=1, le=50),
    db: AsyncSession = Depends(get_postgres_db),
) -> List[SprintVelocityItemSchema]:
    """
    Returns completed story points per sprint for velocity tracking.
    Fetches a single sprint (computed live if active) or a series of completed sprints.
    """
    service = ReportsService(db)
    return await service.get_velocity_report(
        project_id=project_id,
        sprint_id=sprint_id,
        limit=limit,
    )
