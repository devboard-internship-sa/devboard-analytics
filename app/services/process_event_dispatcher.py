import uuid
from datetime import datetime
from typing import Any, Dict

from sqlalchemy.ext.asyncio import AsyncSession

from app.config.logging import logger
from app.infrastructure.postgres.repositories import (
    SprintSnapshotRepository,
    TicketExternalActivityRepository,
    TicketSnapshotRepository,
    TicketStatusHistoryRepository,
    UserActivitySummaryRepository,
)
from app.schemas import (
    EventType,
    MongoEventDocument,
    SprintSnapshotRecordSchema,
    SprintSnapshotUpdateSchema,
    TicketExternalActivityPayloadSchema,
    TicketSnapshotPayloadSchema,
    TicketSnapshotUpdatePayloadSchema,
    TicketStatus,
    TicketStatusHistoryPayloadSchema,
    UserActivityRecordSchema,
)


class ProcessEventDispatcher:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.ticket_snapshot_repo = TicketSnapshotRepository(session)
        self.ticket_status_history_repo = TicketStatusHistoryRepository(session)
        self.user_activity_repo = UserActivitySummaryRepository(session)
        self.sprint_snapshot_repo = SprintSnapshotRepository(session)
        self.ticket_external_activity_repo = TicketExternalActivityRepository(session)

    async def process_event(self, event: Dict[str, Any]):
        data = MongoEventDocument.model_validate(event)

        if data.event_type == EventType.TICKET_CREATED:
            await self._handle_ticket_created(data)
        elif data.event_type == EventType.TICKET_UPDATED:
            await self._handle_ticket_updated(data)
        elif data.event_type == EventType.TICKET_BULK_UPDATED:
            await self._handle_ticket_bulk_updated(data)
        elif data.event_type == EventType.TICKET_DELETED:
            await self._handle_ticket_deleted(data)
        elif data.event_type == EventType.COMMENT_CREATED:
            await self._handle_comment_created(data)

        elif data.event_type == EventType.SPRINT_CREATED:
            await self._handle_sprint_created(data)
        elif data.event_type in (EventType.SPRINT_STARTED, EventType.SPRINT_COMPLETED):
            await self._handle_sprint_transition(data)
        elif data.event_type == EventType.SPRINT_DELETED:
            await self._handle_sprint_deleted(data)

        elif data.event_type in (
            EventType.GITHUB_PUSH,
            EventType.GITHUB_PULL_REQUEST,
            EventType.GITLAB_PUSH,
            EventType.GITLAB_MERGE_REQUEST,
        ):
            await self._handle_git_event(data)

        else:
            logger.debug(f"Unhandled event type: {data.event_type}")

    async def _handle_ticket_created(self, data: MongoEventDocument) -> None:
        """Create ticket snapshot, status history and user activity rows."""
        payload_data = data.payload.copy()
        payload_data["team_id"] = data.team_id
        payload_data["last_updated_at"] = data.occurred_at

        ticket = TicketSnapshotPayloadSchema.model_validate(payload_data)
        await self.ticket_snapshot_repo.upsert(ticket)

        payload_data["to_status"] = payload_data.get("status")
        changed_at = payload_data.get("created_at") or data.occurred_at
        payload_data["changed_at"] = changed_at

        ticket_history = TicketStatusHistoryPayloadSchema.model_validate(payload_data)
        await self.ticket_status_history_repo.create(ticket_history)

        if data.actor_id:
            if isinstance(changed_at, str):
                changed_at = datetime.fromisoformat(changed_at)

            activity_data = UserActivityRecordSchema(
                user_id=data.actor_id,
                project_id=data.project_id,
                team_id=data.team_id,
                activity_date=changed_at.date(),
                tickets_created=1,
            )
            await self.user_activity_repo.record_activity(activity_data)

    async def _handle_ticket_updated(self, data: MongoEventDocument) -> None:
        """Update ticket snapshot and insert a new row in status history.
        If status is done, record how many tasks and story points the user completed."""
        payload = data.payload or {}
        ticket_id = payload.get("ticket_id")
        if not ticket_id:
            return

        changes = payload.get("changes") or {}
        updated_at = payload.get("updated_at") or data.occurred_at

        await self._apply_ticket_snapshot_update(
            ticket_id=ticket_id,
            changes=changes,
            updated_at=updated_at,
        )
        await self._record_ticket_status_history(
            user_id=data.actor_id,
            ticket_id=ticket_id,
            project_id=data.project_id,
            team_id=data.team_id,
            changes=changes,
            fallback_data=payload,
            changed_at=updated_at,
        )

    async def _handle_ticket_bulk_updated(self, data: MongoEventDocument) -> None:
        """Bulk update ticket snapshot and insert a new row in ticket status history.
        If status is done, record how many tasks and story points the user completed."""
        items = data.payload.get("items") or []
        for item in items:
            if not isinstance(item, dict):
                continue

            ticket_id = item.get("ticket_id")
            if not ticket_id:
                continue

            changes = dict(item.get("changes"))
            updated_at = item.get("updated_at") or data.occurred_at

            await self._apply_ticket_snapshot_update(
                ticket_id=ticket_id,
                changes=changes,
                updated_at=updated_at,
            )

            await self._record_ticket_status_history(
                user_id=data.actor_id,
                ticket_id=ticket_id,
                project_id=data.project_id,
                team_id=data.team_id,
                changes=changes,
                fallback_data=item,
                changed_at=updated_at,
            )

    async def _handle_ticket_deleted(self, data: MongoEventDocument) -> None:
        ticket_id = data.payload.get("ticket_id")
        if not ticket_id:
            return

        payload = {"deleted_at": data.payload.get("deleted_at")}

        deleted_ticket = TicketSnapshotUpdatePayloadSchema.model_validate(payload)
        await self.ticket_snapshot_repo.update_partial(
            ticket_id=ticket_id, data=deleted_ticket
        )

    async def _apply_ticket_snapshot_update(
        self,
        ticket_id: uuid.UUID | str,
        changes: Dict[str, Any],
        updated_at: datetime,
    ) -> None:
        """Extracts delta fields from changes and updates TicketSnapshot."""
        payload = {}
        for field, val in changes.items():
            if isinstance(val, dict) and "new" in val:
                payload[field] = val["new"]

        if not payload:
            return

        payload["last_updated_at"] = updated_at
        updated_ticket = TicketSnapshotUpdatePayloadSchema.model_validate(payload)
        await self.ticket_snapshot_repo.update_partial(
            ticket_id=ticket_id, data=updated_ticket
        )

    async def _record_ticket_status_history(
        self,
        user_id: uuid.UUID | str,
        ticket_id: uuid.UUID | str,
        project_id: uuid.UUID | str,
        team_id: uuid.UUID | str,
        changes: Dict[str, Any],
        fallback_data: Dict[str, Any],
        changed_at: datetime,
    ) -> None:
        """Records a new row in TicketStatusHistory if status changed.
        If status is done, record how many tasks and story points the user completed."""
        status_change = changes.get("status")
        if not (isinstance(status_change, dict) and "new" in status_change):
            return

        sprint_change = changes.get("sprint_id")
        sp_change = changes.get("story_points")

        sprint_id = (
            sprint_change.get("new")
            if isinstance(sprint_change, dict)
            else fallback_data.get("sprint_id")
        )
        story_points = (
            sp_change.get("new")
            if isinstance(sp_change, dict)
            else fallback_data.get("story_points")
        )

        ticket_history = TicketStatusHistoryPayloadSchema(
            ticket_id=ticket_id,
            project_id=project_id,
            team_id=team_id,
            sprint_id=sprint_id,
            from_status=status_change.get("old"),
            to_status=status_change.get("new"),
            story_points=story_points,
            changed_at=changed_at,
        )
        await self.ticket_status_history_repo.create(ticket_history)

        if status_change.get("new") == TicketStatus.DONE:
            if isinstance(changed_at, str):
                changed_at = datetime.fromisoformat(changed_at)

            activity_data = UserActivityRecordSchema(
                user_id=user_id,
                project_id=project_id,
                team_id=team_id,
                activity_date=changed_at.date(),
                tickets_completed=1,
                story_points_completed=story_points or 0,
            )

            await self.user_activity_repo.record_activity(activity_data)

    async def _handle_comment_created(self, data: MongoEventDocument) -> None:
        """Record how many comments a user created per day."""
        if data.actor_id:
            changed_at = data.payload.get("created_at") or data.occurred_at
            if isinstance(changed_at, str):
                changed_at = datetime.fromisoformat(changed_at)

            activity_data = UserActivityRecordSchema(
                user_id=data.actor_id,
                project_id=data.project_id,
                team_id=data.team_id,
                activity_date=changed_at.date(),
                comments_added=1,
            )

            await self.user_activity_repo.record_activity(activity_data)

    async def _handle_sprint_created(self, data: MongoEventDocument) -> None:
        """Create sprint snapshot record."""
        payload = data.payload.copy()
        payload["team_id"] = data.team_id
        payload["updated_at"] = payload.get("created_at") or data.occurred_at

        sprint = SprintSnapshotRecordSchema.model_validate(payload)
        await self.sprint_snapshot_repo.upsert(sprint)

    async def _handle_sprint_deleted(self, data: MongoEventDocument) -> None:
        """Soft delete sprint snapshot record."""
        payload = data.payload.copy()
        payload["updated_at"] = data.occurred_at
        payload["deleted_at"] = data.occurred_at

        sprint = SprintSnapshotUpdateSchema.model_validate(payload)
        await self.sprint_snapshot_repo.update_partial(
            sprint_id=payload.get("sprint_id"), data=sprint
        )

    async def _handle_sprint_transition(self, data: MongoEventDocument) -> None:
        """Updates sprint snapshot metrics based on lifecycle transition (started vs completed)."""
        payload = data.payload.copy()
        sprint_id = payload.get("sprint_id")
        if not sprint_id:
            return

        payload["updated_at"] = data.occurred_at

        if data.event_type == EventType.SPRINT_STARTED:
            payload[
                "committed_points"
            ] = await self.sprint_snapshot_repo.get_committed_points(sprint_id)
        elif data.event_type == EventType.SPRINT_COMPLETED:
            payload[
                "completed_points"
            ] = await self.sprint_snapshot_repo.get_completed_points(sprint_id)

        sprint = SprintSnapshotUpdateSchema.model_validate(payload)
        await self.sprint_snapshot_repo.update_partial(sprint_id=sprint_id, data=sprint)

    async def _handle_git_event(self, data: MongoEventDocument) -> None:
        """
        Records tickets mentioned in Git push / PR / MR events
        if they exist in TicketSnapshot.
        """
        payload = data.payload or {}
        ticket_contexts = payload.get("ticket_contexts") or []

        delivery_id = payload.get("delivery_id")
        if not delivery_id or not isinstance(ticket_contexts, list):
            return

        for context in ticket_contexts:
            if not isinstance(context, dict):
                continue

            ticket_key = context.get("ticket_key")
            if not ticket_key:
                continue

            # Verify that the ticket belongs to this project in the snapshot table
            exists = await self.ticket_snapshot_repo.check_ticket_key_exists(
                ticket_key=ticket_key, project_id=data.project_id
            )
            if not exists:
                continue

            activity_data = {
                **context,
                "project_id": data.project_id,
                "team_id": data.team_id,
                "source": data.source,
                "delivery_id": delivery_id,
            }

            activity_record = TicketExternalActivityPayloadSchema.model_validate(
                activity_data
            )
            await self.ticket_external_activity_repo.create(activity_record)
