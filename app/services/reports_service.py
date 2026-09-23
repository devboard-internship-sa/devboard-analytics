import uuid
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.postgres.repositories import (
    DailyProjectSnapshotRepository,
    SprintSnapshotRepository,
    UserActivitySummaryRepository,
)
from app.schemas import (
    BurndownPointSchema,
    BurndownReportResponse,
    DailyProjectSummaryItemSchema,
    DailyUserActivityItem,
    SprintStatus,
    SprintVelocityItemSchema,
    UserActivityReportResponse,
    UserActivityTotals,
)


class ReportsService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.sprint_repo = SprintSnapshotRepository(session)
        self.project_repo = DailyProjectSnapshotRepository(session)
        self.user_repo = UserActivitySummaryRepository(session)

    async def get_velocity_report(
        self,
        project_id: uuid.UUID,
        sprint_id: Optional[uuid.UUID] = None,
        limit: int = 10,
        offset: int = 0,
    ) -> Tuple[List[SprintVelocityItemSchema], int]:
        sprints, total = await self.sprint_repo.get_velocity_report(
            project_id=project_id,
            sprint_id=sprint_id,
            limit=limit,
            offset=offset,
        )

        items = [
            SprintVelocityItemSchema(
                sprint_id=sprint.sprint_id,
                sprint_name=sprint.name,
                completed_points=sprint.completed_points or 0,
            )
            for sprint in sprints
        ]

        return items, total

    async def get_project_summary_report(
        self, project_id: uuid.UUID
    ) -> List[DailyProjectSummaryItemSchema]:
        project_summary = await self.project_repo.get_project_summary(
            project_id=project_id
        )

        return [
            DailyProjectSummaryItemSchema(
                todo_count=ps.todo_count,
                in_progress_count=ps.in_progress_count,
                done_count=ps.done_count,
                points_completed=ps.points_completed,
                snapshot_date=ps.snapshot_date,
            )
            for ps in project_summary
        ]

    async def get_activity_report(
        self,
        project_id: uuid.UUID,
        user_id: Optional[uuid.UUID] = None,
        since: Optional[date] = None,
        until: Optional[date] = None,
    ) -> UserActivityReportResponse:
        """Aggregates user activity metrics and builds daily breakdowns for trends."""
        until_date = until or datetime.now(timezone.utc).date()
        since_date = since or (until_date - timedelta(days=30))

        records = await self.user_repo.get_activity_summaries(
            project_id, since_date, until_date, user_id
        )

        include_breakdown = (until_date - since_date).days <= 30
        users = {}

        for record in records:
            if record.user_id not in users:
                users[record.user_id] = UserActivityTotals(
                    user_id=record.user_id,
                    tickets_created=0,
                    tickets_completed=0,
                    comments_added=0,
                    daily_breakdown=[] if include_breakdown else None,
                )

            user_totals = users[record.user_id]
            user_totals.tickets_created += record.tickets_created
            user_totals.tickets_completed += record.tickets_completed
            user_totals.comments_added += record.comments_added

            if include_breakdown and user_totals.daily_breakdown is not None:
                user_totals.daily_breakdown.append(
                    DailyUserActivityItem(
                        date=record.activity_date,
                        tickets_created=record.tickets_created,
                        tickets_completed=record.tickets_completed,
                        comments_added=record.comments_added,
                    )
                )

        return UserActivityReportResponse(
            project_id=project_id,
            since=since_date,
            until=until_date,
            users=list(users.values()),
        )

    async def get_burndown_report(
        self, project_id: uuid.UUID, sprint_id: uuid.UUID
    ) -> BurndownReportResponse:
        """Computes daily remaining points and ideal reference line for
        active or completed sprints."""
        sprint = await self.sprint_repo.get_sprint_by_id(project_id, sprint_id)

        if not sprint:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Sprint not found for the specified project.",
            )

        if sprint.status == SprintStatus.PLANNED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Burndown report is unavailable for sprints that have not started.",
            )

        if not sprint.start_date:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Sprint does not have a start date configured.",
            )

        today = datetime.now(timezone.utc).date()
        effective_end_date = sprint.end_date or today

        if effective_end_date < sprint.start_date:
            effective_end_date = sprint.start_date

        live_committed = await self.sprint_repo.get_committed_points(sprint_id)
        daily_completions = await self.sprint_repo.get_sprint_daily_completions(
            sprint_id
        )

        # Guard against scope added mid-sprint or sprints started empty
        total_completed = sum(daily_completions.values())
        total_committed = max(live_committed, total_completed)

        total_days = (effective_end_date - sprint.start_date).days
        total_days = max(total_days, 1)

        timeline = []
        cumulative_done = 0
        current_day = sprint.start_date

        while current_day <= effective_end_date:
            cumulative_done += daily_completions.get(current_day, 0)

            # Ideal slope decreases linearly to 0 at effective_end_date
            elapsed_days = (current_day - sprint.start_date).days
            fraction_remaining = max(0.0, 1.0 - (elapsed_days / total_days))
            ideal_val = round(total_committed * fraction_remaining, 2)

            # Plot actuals up to today if active, or across entire span if completed
            if sprint.status != SprintStatus.COMPLETED and current_day > today:
                remaining_val = None
            else:
                remaining_val = max(0, total_committed - cumulative_done)

            timeline.append(
                BurndownPointSchema(
                    date=current_day,
                    remaining_points=remaining_val,
                    ideal_points=ideal_val,
                )
            )

            current_day += timedelta(days=1)

        return BurndownReportResponse(
            project_id=project_id,
            sprint_id=sprint.sprint_id,
            sprint_name=sprint.name,
            status=sprint.status,
            total_points=total_committed,
            start_date=sprint.start_date,
            end_date=effective_end_date,
            data=timeline,
        )
