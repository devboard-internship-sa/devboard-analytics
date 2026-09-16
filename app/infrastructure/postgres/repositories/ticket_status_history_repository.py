from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.postgres.models import TicketStatusHistory
from app.schemas import TicketStatusHistoryPayloadSchema


class TicketStatusHistoryRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, data: TicketStatusHistoryPayloadSchema) -> None:
        """Idempotently inserts a status transition record."""
        query = (
            insert(TicketStatusHistory)
            .values(**data.model_dump())
            .on_conflict_do_nothing(constraint="uq_ticket_status_transition")
        )
        await self.db.execute(query)
