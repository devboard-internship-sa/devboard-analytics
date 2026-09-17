import uuid
from datetime import date, datetime, time, timezone
from typing import Dict, List, Tuple

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.postgres.models import (
    DailyProjectSnapshot,
    TicketSnapshot,
    TicketStatusHistory,
)
from app.schemas import TicketStatus
from app.schemas.daily_project_snapshot import DailyProjectSnapshotSchema


class DailyProjectSnapshotRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def upsert_snapshot(self, data: DailyProjectSnapshotSchema) -> None:
        """Upserts a daily snapshot row on conflict of (project_id, snapshot_date)."""
        query = (
            insert(DailyProjectSnapshot)
            .values(**data.model_dump())
            .on_conflict_do_update(
                constraint="uq_daily_project_snapshot",
                set_={
                    "todo_count": data.todo_count,
                    "in_progress_count": data.in_progress_count,
                    "done_count": data.done_count,
                    "points_completed": data.points_completed,
                    "total_points": data.total_points,
                },
            )
        )
        await self.db.execute(query)

    async def get_current_ticket_metrics(
        self,
    ) -> List[Tuple[uuid.UUID, uuid.UUID, int, int, int, int]]:
        """
        Aggregates live counts and total story points from TicketSnapshot per project.
        Returns: (project_id, team_id, todo_count, in_prog_count, done_count, total_points)
        """
        query = (
            select(
                TicketSnapshot.project_id,
                TicketSnapshot.team_id,
                func.count(TicketSnapshot.ticket_id)
                .filter(func.lower(TicketSnapshot.status) == TicketStatus.TO_DO)
                .label("todo_count"),
                func.count(TicketSnapshot.ticket_id)
                .filter(func.lower(TicketSnapshot.status) == TicketStatus.IN_PROGRESS)
                .label("in_progress_count"),
                func.count(TicketSnapshot.ticket_id)
                .filter(func.lower(TicketSnapshot.status) == TicketStatus.DONE)
                .label("done_count"),
                func.coalesce(func.sum(TicketSnapshot.story_points), 0).label(
                    "total_points"
                ),
            )
            .where(TicketSnapshot.deleted_at.is_(None))
            .group_by(TicketSnapshot.project_id, TicketSnapshot.team_id)
        )

        result = await self.db.execute(query)
        return result.all()

    async def get_completed_points_for_date(
        self, target_date: date
    ) -> Dict[uuid.UUID, int]:
        """
        Sums story points for tickets that transitioned to 'done' on target_date.
        Uses TicketStatusHistory to capture intraday completions even if tickets moved since.
        """
        start_dt = datetime.combine(target_date, time.min, tzinfo=timezone.utc)
        end_dt = datetime.combine(target_date, time.max, tzinfo=timezone.utc)

        query = (
            select(
                TicketStatusHistory.project_id,
                func.coalesce(func.sum(TicketStatusHistory.story_points), 0),
            )
            .where(
                TicketStatusHistory.to_status == TicketStatus.DONE,
                TicketStatusHistory.changed_at >= start_dt,
                TicketStatusHistory.changed_at <= end_dt,
            )
            .group_by(TicketStatusHistory.project_id)
        )

        result = await self.db.execute(query)

        return {project_id: int(points) for project_id, points in result.all()}
