from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.postgres.models import TicketSnapshot
from app.schemas import TicketSnapshotPayloadSchema


class TicketSnapshotRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def upsert(self, data: TicketSnapshotPayloadSchema) -> None:
        query = (
            insert(TicketSnapshot)
            .values(**data.model_dump())
            .on_conflict_do_update(
                index_elements=[TicketSnapshot.ticket_id],
                set_=data.model_dump(exclude={"ticket_id", "created_at"}),
            )
        )
        await self.db.execute(query)
