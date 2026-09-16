import uuid

from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.postgres.models import TicketSnapshot
from app.schemas import TicketSnapshotPayloadSchema, TicketSnapshotUpdatePayloadSchema


class TicketSnapshotRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def upsert(self, data: TicketSnapshotPayloadSchema) -> None:
        """Used for creation events containing the complete entity state."""
        query = (
            insert(TicketSnapshot)
            .values(**data.model_dump())
            .on_conflict_do_update(
                index_elements=[TicketSnapshot.ticket_id],
                set_=data.model_dump(exclude={"ticket_id", "created_at"}),
            )
        )
        await self.db.execute(query)

    async def update_partial(
        self, ticket_id: uuid.UUID | str, data: TicketSnapshotUpdatePayloadSchema
    ) -> None:
        """Used for update events containing only modified fields"""
        values = data.model_dump(exclude_unset=True)
        if not values:
            return

        query = (
            update(TicketSnapshot)
            .where(TicketSnapshot.ticket_id == ticket_id)
            .values(**values)
        )

        await self.db.execute(query)
