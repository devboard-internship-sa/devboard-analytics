import uuid

from fastapi import APIRouter, Depends, Query, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from sqlalchemy.ext.asyncio import AsyncSession

from app.config.internal import verify_internal_service_key
from app.infrastructure.mongo.connection import get_mongo_db
from app.infrastructure.postgres.connection import get_postgres_db
from app.schemas import PaginatedActivityFeedResponse, PaginatedTicketActivityResponse
from app.services.activity_feed_service import ActivityFeedService

router = APIRouter(
    prefix="/api/activity",
    tags=["activity"],
    # dependencies=[Depends(verify_internal_service_key)],
)


@router.get(
    "/projects/{project_id}/",
    response_model=PaginatedActivityFeedResponse,
    status_code=status.HTTP_200_OK,
)
async def get_project_activity(
    project_id: uuid.UUID,
    limit: int = Query(20, ge=20, le=100, description="Number of items to return"),
    skip: int = Query(0, ge=0, description="Offset to skip items for pagination"),
    db: AsyncIOMotorDatabase = Depends(get_mongo_db),
):
    """Retrieves a paginated human-readable activity feed for a specific project
    sorted most recent first."""
    service = ActivityFeedService(mongo_db=db)
    return await service.get_project_activity_feed(
        project_id=project_id, limit=limit, skip=skip
    )


@router.get(
    "/tickets/{ticket_id}/",
    response_model=PaginatedTicketActivityResponse,
    status_code=status.HTTP_200_OK,
)
async def get_ticket_activity(
    ticket_id: uuid.UUID,
    limit: int = Query(20, ge=20, le=100, description="Number of items to return"),
    skip: int = Query(0, ge=0, description="Offset to skip items for pagination"),
    pg_db: AsyncSession = Depends(get_postgres_db),
):
    """Returns ticket status transitions and external git activities sorted newest first."""
    service = ActivityFeedService(pg_session=pg_db)
    return await service.get_ticket_activity_feed(
        ticket_id=ticket_id, limit=limit, skip=skip
    )
