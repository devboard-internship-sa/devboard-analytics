import uuid
from typing import Sequence

from sqlalchemy import select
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

    async def get_by_ticket_id(
        self, ticket_id: uuid.UUID | str
    ) -> Sequence[TicketStatusHistory]:
        """Retrieves all status transition records for a ticket sorted newest first."""
        query = (
            select(TicketStatusHistory)
            .where(TicketStatusHistory.ticket_id == ticket_id)
            .order_by(TicketStatusHistory.changed_at.desc())
        )
        result = await self.db.execute(query)
        return result.scalars().all()
