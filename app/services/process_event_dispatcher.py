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
    TicketSnapshotUpdatePayloadSchema,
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
        elif data.event_type == EventType.TICKET_UPDATED:
            await self._handle_ticket_updated(data)
        elif data.event_type == EventType.TICKET_DELETED:
            await self._handle_ticket_deleted(data)
        else:
            logger.debug(f"Unhandled event type: {data.event_type}")

    async def _handle_ticket_created(self, data: MongoEventDocument) -> None:
        payload_data = data.payload.copy()
        payload_data["team_id"] = data.team_id
        payload_data["last_updated_at"] = data.occurred_at

        ticket = TicketSnapshotPayloadSchema.model_validate(payload_data)
        await self.ticket_snapshot_repo.upsert(ticket)

        payload_data["to_status"] = payload_data.get("status")
        payload_data["changed_at"] = payload_data.get("created_at") or data.occurred_at

        ticket_history = TicketStatusHistoryPayloadSchema.model_validate(payload_data)
        await self.ticket_status_history_repo.create(ticket_history)

    async def _handle_ticket_updated(self, data: MongoEventDocument) -> None:
        """Update ticket snapshot and insert a new row in ticket status history"""
        ticket_id = data.payload.get("ticket_id")
        if not ticket_id:
            return

        changes = dict(data.payload.get("changes", {}))

        # Build partial payload for Snapshot Update
        payload = {}
        for field, val in changes.items():
            if isinstance(val, dict) and "new" in val:
                payload[field] = val["new"]

        if not payload:
            return

        payload["last_updated_at"] = data.occurred_at or data.payload.get("updated_at")

        updated_ticket = TicketSnapshotUpdatePayloadSchema.model_validate(payload)
        await self.ticket_snapshot_repo.update_partial(
            ticket_id=ticket_id, data=updated_ticket
        )

        # Record Status History if status changed
        if "status" in changes and isinstance(changes["status"], dict):
            status_change = changes["status"]
            sprint_change = changes.get("sprint_id")
            story_points_change = changes.get("story_points")

            sprint_id = (
                sprint_change.get("new") if isinstance(sprint_change, dict) else None
            )
            story_points = (
                story_points_change.get("new")
                if isinstance(story_points_change, dict)
                else None
            )

            ticket_history = TicketStatusHistoryPayloadSchema(
                ticket_id=ticket_id,
                project_id=data.project_id,
                team_id=data.team_id,
                sprint_id=sprint_id,
                from_status=status_change.get("old"),
                to_status=status_change.get("new"),
                story_points=story_points,
                changed_at=data.payload.get("updated_at") or data.occurred_at,
            )
            await self.ticket_status_history_repo.create(ticket_history)

    async def _handle_ticket_bulk_updated(self, data: MongoEventDocument) -> None:
        pass

    async def _handle_ticket_deleted(self, data: MongoEventDocument) -> None:
        ticket_id = data.payload.get("ticket_id")
        if not ticket_id:
            return

        payload = {"deleted_at": data.payload.get("deleted_at")}

        deleted_ticket = TicketSnapshotUpdatePayloadSchema.model_validate(payload)
        await self.ticket_snapshot_repo.update_partial(
            ticket_id=ticket_id, data=deleted_ticket
        )
