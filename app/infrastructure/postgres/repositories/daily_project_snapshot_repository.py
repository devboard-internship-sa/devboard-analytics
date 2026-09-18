import uuid
from datetime import date, datetime, time, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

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

    def _build_metric_aggregates(self, target: Any) -> Sequence[Any]:
        """
        Builds the shared SELECT projection for project ticket distributions.
        'target' can be either the TicketSnapshot model or a subquery table.
        """
        return [
            target.project_id,
            target.team_id,
            func.count(target.ticket_id)
            .filter(func.lower(target.status) == TicketStatus.TO_DO)
            .label("todo_count"),
            func.count(target.ticket_id)
            .filter(func.lower(target.status) == TicketStatus.IN_PROGRESS)
            .label("in_progress_count"),
            func.count(target.ticket_id)
            .filter(func.lower(target.status) == TicketStatus.DONE)
            .label("done_count"),
            func.coalesce(func.sum(target.story_points), 0).label("total_points"),
        ]

    async def get_current_ticket_metrics(
        self,
    ) -> List[Tuple[uuid.UUID, uuid.UUID, int, int, int, int]]:
        """
        Aggregates live counts and total story points from TicketSnapshot per project.
        Returns: (project_id, team_id, todo_count, in_prog_count, done_count, total_points)
        """
        query = (
            select(*self._build_metric_aggregates(TicketSnapshot))
            .where(TicketSnapshot.deleted_at.is_(None))
            .group_by(TicketSnapshot.project_id, TicketSnapshot.team_id)
        )

        result = await self.db.execute(query)
        return result.all()

    async def get_ticket_metrics_for_date(
        self, target_date: date
    ) -> List[Tuple[uuid.UUID, uuid.UUID, int, int, int, int]]:
        """
        Reconstructs the ticket status distribution as of 23:59:59 UTC on target_date.
        Returns: (project_id, team_id, todo_count, in_prog_count, done_count, total_points)
        """
        end_of_day = datetime.combine(target_date, time.max, tzinfo=timezone.utc)

        # Subquery: Find the latest status transition for each ticket up to end_of_day
        latest_status_subq = (
            select(
                TicketStatusHistory.ticket_id,
                TicketStatusHistory.project_id,
                TicketStatusHistory.team_id,
                TicketStatusHistory.to_status.label("status"),
                TicketStatusHistory.story_points,
            )
            .where(TicketStatusHistory.changed_at <= end_of_day)
            .distinct(TicketStatusHistory.ticket_id)
            .order_by(
                TicketStatusHistory.ticket_id, TicketStatusHistory.changed_at.desc()
            )
            .subquery("latest_ticket_status")
        )

        # Outer query: Filter out deleted tickets and aggregate counts
        query = (
            select(*self._build_metric_aggregates(latest_status_subq.c))
            .join(
                TicketSnapshot,
                TicketSnapshot.ticket_id == latest_status_subq.c.ticket_id,
            )
            .where(
                (TicketSnapshot.deleted_at.is_(None))
                | (TicketSnapshot.deleted_at > end_of_day)
            )
            .group_by(
                latest_status_subq.c.project_id,
                latest_status_subq.c.team_id,
            )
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

    async def get_project_summary(
        self, project_id: uuid.UUID, limit: Optional[int] = 7
    ) -> List[DailyProjectSnapshot]:
        """Fetches current ticket counts and story points completed for the project
        for the last n days."""
        query = (
            select(DailyProjectSnapshot)
            .where(DailyProjectSnapshot.project_id == project_id)
            .order_by(DailyProjectSnapshot.snapshot_date.desc())
            .limit(limit)
        )

        result = await self.db.execute(query)
        project_summary = list(result.scalars().all())

        if not project_summary:
            return []

        project_summary.reverse()
        return project_summary
