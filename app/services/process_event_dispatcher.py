from typing import Any, Dict

from sqlalchemy.ext.asyncio import AsyncSession

from app.config.logging import logger
from app.infrastructure.postgres.repositories import (
    TicketSnapshotRepository,
    TicketStatusHistoryRepository,
)
from app.schemas import (
    EventType,
    MongoEventDocument,
    TicketSnapshotPayloadSchema,
    TicketStatusHistoryPayloadSchema,
)


class ProcessEventDispatcher:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.ticket_snapshot_repo = TicketSnapshotRepository(session)
        self.ticket_status_history_repo = TicketStatusHistoryRepository(session)

    async def process_event(self, event: Dict[str, Any]):
        data = MongoEventDocument.model_validate(event)

        if data.event_type == EventType.TICKET_CREATED:
            await self._handle_ticket_created(data)
        else:
            logger.debug(f"Unhandled event type: {data.event_type}")

    async def _handle_ticket_created(self, data: MongoEventDocument) -> None:
        payload_data = data.payload.copy()
        payload_data["team_id"] = data.team_id

        ticket = TicketSnapshotPayloadSchema.model_validate(payload_data)
        await self.ticket_snapshot_repo.upsert(ticket)

        payload_data["to_status"] = payload_data.get("status")
        payload_data["changed_at"] = payload_data.get("created_at") or data.occurred_at

        ticket_history = TicketStatusHistoryPayloadSchema.model_validate(payload_data)
        await self.ticket_status_history_repo.create(ticket_history)
