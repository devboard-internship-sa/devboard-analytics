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
