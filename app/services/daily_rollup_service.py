from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.config.logging import logger
from app.infrastructure.postgres.repositories import DailyProjectSnapshotRepository
from app.schemas import DailyProjectSnapshotSchema


class DailyRollupService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repo = DailyProjectSnapshotRepository(session)

    async def run_daily_rollup(self, snapshot_date: Optional[date] = None) -> int:
        """
        Aggregates live ticket counts from TicketSnapshot and day-specific
        completions from TicketStatusHistory, upserting rows into DailyProjectSnapshot.
        If target date is not the current day, it reconstructs ticket status from history.
        """
        today = datetime.now(timezone.utc).date()
        target_date = snapshot_date or today
        logger.info(f"Running daily project rollup for date: {target_date}")

        # Fetch current ticket distribution per project
        if target_date == today:
            project_metrics = await self.repo.get_current_ticket_metrics()
        else:
            project_metrics = await self.repo.get_ticket_metrics_for_date(target_date)

        # Fetch intraday completed points from status transitions
        completed_points_map = await self.repo.get_completed_points_for_date(
            target_date
        )

        # Assemble and upsert snapshot records
        processed_count = 0
        for (
            project_id,
            team_id,
            todo_count,
            in_progress_count,
            done_count,
            total_points,
        ) in project_metrics:
            daily_points_done = completed_points_map.get(project_id, 0)

            snapshot = DailyProjectSnapshotSchema(
                project_id=project_id,
                team_id=team_id,
                snapshot_date=target_date,
                todo_count=int(todo_count),
                in_progress_count=int(in_progress_count),
                done_count=int(done_count),
                points_completed=int(daily_points_done),
                total_points=int(total_points),
            )

            await self.repo.upsert_snapshot(snapshot)
            processed_count += 1

        logger.info(
            f"Successfully rolled up {processed_count} projects for {target_date}"
        )
        return processed_count
