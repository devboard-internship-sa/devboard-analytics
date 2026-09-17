import uuid

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.postgres.models import SprintSnapshot, TicketSnapshot
from app.schemas import SprintSnapshotRecordSchema, SprintSnapshotUpdateSchema


class SprintSnapshotRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def upsert(self, data: SprintSnapshotRecordSchema) -> None:
        """
        Used for sprint creation events containing the complete entity state.
        """
        insert_query = insert(SprintSnapshot).values(**data.model_dump())

        upsert_query = insert_query.on_conflict_do_update(
            index_elements=[SprintSnapshot.sprint_id],
            set_=data.model_dump(
                exclude={"sprint_id", "project_id", "team_id", "created_at"}
            ),
        )
        await self.db.execute(upsert_query)

    async def update_partial(
        self, sprint_id: uuid.UUID | str, data: SprintSnapshotUpdateSchema
    ) -> None:
        """
        Used for sprint start, completion or deletion events
        containing partial or changed fields.
        """
        values = data.model_dump(exclude_unset=True)
        if not values:
            return

        query = (
            update(SprintSnapshot)
            .where(SprintSnapshot.sprint_id == sprint_id)
            .values(**values)
        )
        await self.db.execute(query)

    async def get_committed_points(self, sprint_id: uuid.UUID | str) -> int:
        """
        Returns the sum of story points for non-deleted tickets
        assigned to the sprint.
        """
        query = select(func.coalesce(func.sum(TicketSnapshot.story_points), 0)).where(
            TicketSnapshot.sprint_id == sprint_id, TicketSnapshot.deleted_at.is_(None)
        )
        result = await self.db.scalar(query)
        return int(result or 0)

    async def get_completed_points(self, sprint_id: uuid.UUID | str) -> int:
        """
        Returns the sum of completed story points for non-deleted tickets
        assigned to the sprint that have the status done.
        """
        query = select(func.coalesce(func.sum(TicketSnapshot.story_points), 0)).where(
            TicketSnapshot.sprint_id == sprint_id,
            TicketSnapshot.status == "done",
            TicketSnapshot.deleted_at.is_(None),
        )
        result = await self.db.scalar(query)
        return int(result or 0)
