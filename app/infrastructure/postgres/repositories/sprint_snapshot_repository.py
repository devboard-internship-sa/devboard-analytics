import uuid
from datetime import date
from typing import Dict, List, Optional, Tuple

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.postgres.models import (
    SprintSnapshot,
    TicketSnapshot,
    TicketStatusHistory,
)
from app.schemas import (
    SprintSnapshotRecordSchema,
    SprintSnapshotUpdateSchema,
    SprintStatus,
    TicketStatus,
)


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
            TicketSnapshot.status == TicketStatus.DONE,
            TicketSnapshot.deleted_at.is_(None),
        )
        result = await self.db.scalar(query)
        return int(result or 0)

    async def get_velocity_report(
        self,
        project_id: uuid.UUID,
        sprint_id: Optional[uuid.UUID] = None,
        limit: int = 10,
        offset: int = 0,
    ) -> Tuple[List[SprintSnapshot], int]:
        """
        Fetches completed points for a specific sprint or recent completed sprints.
        If a specific active sprint is queried, computes live completed points from TicketSnapshot.
        """
        query = select(SprintSnapshot).where(
            SprintSnapshot.project_id == project_id,
            SprintSnapshot.deleted_at.is_(None),
        )

        if sprint_id:
            query = query.where(SprintSnapshot.sprint_id == sprint_id)
        else:
            query = (
                query.where(SprintSnapshot.status == SprintStatus.COMPLETED)
                .order_by(
                    SprintSnapshot.end_date.desc().nulls_last(),
                    SprintSnapshot.created_at.desc(),
                )
                .limit(limit)
                .offset(offset)
            )

        result = await self.db.execute(query)
        sprints = list(result.scalars().all())

        if not sprints:
            return [], 0

        if sprint_id:
            target_sprint = sprints[0]
            if target_sprint.status != SprintStatus.COMPLETED:
                points_query = select(
                    func.coalesce(func.sum(TicketSnapshot.story_points), 0)
                ).where(
                    TicketSnapshot.sprint_id == target_sprint.sprint_id,
                    func.lower(TicketSnapshot.status) == TicketStatus.DONE,
                    TicketSnapshot.deleted_at.is_(None),
                )
                live_points = (await self.db.execute(points_query)).scalar_one()

                self.db.expunge(target_sprint)
                target_sprint.completed_points = int(live_points)

            return [target_sprint], 1

        count_query = select(func.count()).where(
            SprintSnapshot.project_id == project_id,
            SprintSnapshot.deleted_at.is_(None),
            SprintSnapshot.status == SprintStatus.COMPLETED,
        )
        total = (await self.db.execute(count_query)).scalar_one()

        sprints.reverse()
        return sprints, total

    async def get_sprint_by_id(
        self, project_id: uuid.UUID, sprint_id: uuid.UUID
    ) -> Optional[SprintSnapshot]:
        """Retrieves a single sprint snapshot by project and sprint ID."""
        query = select(SprintSnapshot).where(
            SprintSnapshot.project_id == project_id,
            SprintSnapshot.sprint_id == sprint_id,
            SprintSnapshot.deleted_at.is_(None),
        )

        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def get_sprint_daily_completions(
        self, sprint_id: uuid.UUID
    ) -> Dict[date, int]:
        """Aggregates net story points completed per calendar day for the sprint."""
        # Find the earliest or latest definitive 'done' transition per ticket
        subq = (
            select(
                TicketStatusHistory.ticket_id,
                TicketStatusHistory.story_points,
                func.date(TicketStatusHistory.changed_at).label("done_date"),
            )
            .where(
                TicketStatusHistory.sprint_id == sprint_id,
                func.lower(TicketStatusHistory.to_status) == TicketStatus.DONE,
            )
            .distinct(TicketStatusHistory.ticket_id)
            .order_by(
                TicketStatusHistory.ticket_id,
                TicketStatusHistory.changed_at.desc(),
            )
            .subquery()
        )

        query = select(
            subq.c.done_date,
            func.coalesce(func.sum(subq.c.story_points), 0).label("points"),
        ).group_by(subq.c.done_date)

        result = await self.db.execute(query)
        return {row.done_date: int(row.points) for row in result.all()}
