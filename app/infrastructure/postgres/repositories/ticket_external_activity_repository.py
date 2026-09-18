from sqlalchemy import Sequence, literal, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.postgres.models import TicketExternalActivity
from app.schemas import TicketExternalActivityPayloadSchema


class TicketExternalActivityRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, data: TicketExternalActivityPayloadSchema) -> None:
        """
        Inserts ticket external activity idempotently.
        Skips commits that have already been recorded for this ticket across other deliveries.
        """
        if data.commit_sha:
            exists_query = (
                select(literal(True))
                .where(
                    TicketExternalActivity.ticket_key == data.ticket_key,
                    TicketExternalActivity.commit_sha == data.commit_sha,
                )
                .limit(1)
            )

            already_recorded = await self.db.scalar(exists_query)
            if already_recorded:
                return

        query = (
            insert(TicketExternalActivity)
            .values(**data.model_dump())
            .on_conflict_do_nothing(constraint="uq_ticket_external_activity_delivery")
        )

        await self.db.execute(query)

    async def get_by_ticket_key(
        self, ticket_key: str
    ) -> Sequence[TicketExternalActivity]:
        """Retrieves all external activities (commits, PRs) for a ticket key."""
        query = (
            select(TicketExternalActivity)
            .where(TicketExternalActivity.ticket_key == ticket_key)
            .order_by(TicketExternalActivity.occurred_at.desc())
        )
        result = await self.db.execute(query)
        return result.scalars().all()
