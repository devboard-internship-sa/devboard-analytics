import uuid
from datetime import date
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.postgres.models import UserActivitySummary
from app.schemas import UserActivityRecordSchema


class UserActivitySummaryRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def record_activity(self, data: UserActivityRecordSchema) -> None:
        """
        Atomically increments user daily metrics using an UPSERT statement.
        """
        insert_query = insert(UserActivitySummary).values(**data.model_dump())

        upsert_query = insert_query.on_conflict_do_update(
            constraint="uq_user_daily_activity",
            set_={
                "tickets_created": (
                    UserActivitySummary.tickets_created
                    + insert_query.excluded.tickets_created
                ),
                "tickets_completed": (
                    UserActivitySummary.tickets_completed
                    + insert_query.excluded.tickets_completed
                ),
                "comments_added": (
                    UserActivitySummary.comments_added
                    + insert_query.excluded.comments_added
                ),
                "story_points_completed": (
                    UserActivitySummary.story_points_completed
                    + insert_query.excluded.story_points_completed
                ),
            },
        )

        await self.db.execute(upsert_query)

    async def get_activity_summaries(
        self,
        project_id: uuid.UUID,
        since_date: date,
        until_date,
        user_id: Optional[uuid.UUID] = None,
    ) -> List[UserActivitySummary]:
        """Fetches the ticket and commont count for users from a project
        in a date range."""
        query = (
            select(UserActivitySummary)
            .where(
                UserActivitySummary.project_id == project_id,
                UserActivitySummary.activity_date >= since_date,
                UserActivitySummary.activity_date <= until_date,
            )
            .order_by(
                UserActivitySummary.user_id, UserActivitySummary.activity_date.asc()
            )
        )

        if user_id:
            query = query.where(UserActivitySummary.user_id == user_id)

        result = await self.db.execute(query)
        return list(result.scalars().all())
