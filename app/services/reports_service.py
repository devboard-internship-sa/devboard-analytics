import uuid
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.postgres.repositories import (
    DailyProjectSnapshotRepository,
    SprintSnapshotRepository,
    UserActivitySummaryRepository,
)
from app.schemas import (
    DailyProjectSummaryItemSchema,
    DailyUserActivityItem,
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
    ) -> List[SprintVelocityItemSchema]:
        sprints = await self.sprint_repo.get_velocity_report(
            project_id=project_id,
            sprint_id=sprint_id,
            limit=limit,
        )

        return [
            SprintVelocityItemSchema(
                sprint_id=sprint.sprint_id,
                sprint_name=sprint.name,
                completed_points=sprint.completed_points or 0,
            )
            for sprint in sprints
        ]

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
