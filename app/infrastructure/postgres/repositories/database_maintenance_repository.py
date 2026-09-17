from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.postgres.models import (
    DailyProjectSnapshot,
    SprintSnapshot,
    TicketExternalActivity,
    TicketSnapshot,
    TicketStatusHistory,
    UserActivitySummary,
)


class DatabaseMaintenanceRepository:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.tracked_models = [
            TicketSnapshot,
            TicketStatusHistory,
            UserActivitySummary,
            SprintSnapshot,
            TicketExternalActivity,
            DailyProjectSnapshot,
        ]

    async def truncate_all_computed_tables(self) -> None:
        """Truncates all analytics-computed tables dynamically from models."""
        table_names = ", ".join(
            f'"{model.__tablename__}"' for model in self.tracked_models
        )
        query = text(f"TRUNCATE TABLE {table_names} CASCADE;")
        await self.db.execute(query)
