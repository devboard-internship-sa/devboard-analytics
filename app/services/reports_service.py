import uuid
from typing import List, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.postgres.repositories.sprint_snapshot_repository import (
    SprintSnapshotRepository,
)
from app.schemas import SprintVelocityItemSchema


class ReportsService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.sprint_repo = SprintSnapshotRepository(session)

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
