from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.postgres.models import TicketStatusHistory
from app.schemas import TicketStatusHistoryPayloadSchema


class TicketStatusHistoryRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, data: TicketStatusHistoryPayloadSchema) -> None:
        ticket_history = TicketStatusHistory(**data.model_dump())
        self.db.add(ticket_history)
        await self.db.flush()
