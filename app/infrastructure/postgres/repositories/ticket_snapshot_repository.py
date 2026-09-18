import uuid
from typing import Optional

from sqlalchemy import literal, select, update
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

    async def check_ticket_key_exists(
        self, ticket_key: str, project_id: uuid.UUID | str
    ) -> bool:
        """Checks if the ticket key mentioned in the git event actually exists."""
        clean_project_id = (
            project_id
            if isinstance(project_id, uuid.UUID)
            else uuid.UUID(str(project_id))
        )
        query = (
            select(literal(True))
            .where(
                TicketSnapshot.ticket_key == ticket_key,
                TicketSnapshot.project_id == clean_project_id,
                TicketSnapshot.deleted_at.is_(None),
            )
            .limit(1)
        )

        result = await self.db.scalar(query)
        return bool(result)

    async def get_ticket_by_id(
        self, ticket_id: uuid.UUID | str
    ) -> Optional[TicketSnapshot]:
        """Retrieves an active ticket snapshot by its UUID."""
        query = select(TicketSnapshot).where(
            TicketSnapshot.ticket_id == ticket_id,
            TicketSnapshot.deleted_at.is_(None),
        )
        result = await self.db.execute(query)
        return result.scalar_one_or_none()
