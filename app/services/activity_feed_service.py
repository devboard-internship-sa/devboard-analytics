import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.mongo.repositories import MongoEventsRepository
from app.infrastructure.postgres.repositories import (
    TicketExternalActivityRepository,
    TicketSnapshotRepository,
)
from app.schemas import (
    ActivityFeedItem,
    EventType,
    MongoEventDocument,
    PaginatedActivityFeedResponse,
    PaginatedTicketActivityResponse,
    TicketActivityItem,
    TicketExternalPayloadSchema,
)

ALLOWED_TICKET_EVENT_TYPES = {
    EventType.TICKET_CREATED,
    EventType.TICKET_UPDATED,
    EventType.TICKET_BULK_UPDATED,
    EventType.TICKET_DELETED,
    EventType.COMMENT_CREATED,
}


def _to_utc(dt: datetime) -> datetime:
    """Ensures datetime comparisons are timezone-aware and comparable."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class ActivityFeedService:
    def __init__(
        self,
        mongo_db: AsyncIOMotorDatabase,
        pg_session: Optional[AsyncSession] = None,
    ):
        self.mongo_repo = MongoEventsRepository(mongo_db)

        self.external_repo = (
            TicketExternalActivityRepository(pg_session)
            if pg_session is not None
            else None
        )
        self.ticket_repo = (
            TicketSnapshotRepository(pg_session) if pg_session is not None else None
        )

    async def get_project_activity_feed(
        self,
        project_id: uuid.UUID,
        limit: int = 20,
        skip: int = 0,
    ) -> PaginatedActivityFeedResponse:
        """Fetches paginated project events from MongoDB and formats them into an
        activity feed."""

        raw_events = await self.mongo_repo.get_project_events(
            project_id=project_id, limit=limit, skip=skip
        )
        total = await self.mongo_repo.count_project_events(project_id=project_id)

        items = []
        for event in raw_events:
            payload = event.get("payload", {})
            title = payload.get("title") or event.get("event_type", "Unknown Event")
            body = payload.get("body") or ""

            items.append(
                ActivityFeedItem(
                    id=event["id"],
                    event_type=event.get("event_type", ""),
                    actor_id=event.get("actor_id"),
                    title=title,
                    body=body,
                    ticket_ids=event.get("ticket_ids", []),
                    ticket_keys=event.get("ticket_keys", []),
                    occurred_at=event["occurred_at"],
                    payload=payload,
                )
            )

        return PaginatedActivityFeedResponse(
            project_id=project_id,
            total=total,
            limit=limit,
            skip=skip,
            items=items,
        )

    async def get_ticket_activity_feed(
        self,
        ticket_id: uuid.UUID,
        limit: int = 20,
        skip: int = 0,
    ) -> PaginatedTicketActivityResponse:
        """Returns ticket domain events from Mongo and external git activity
        from Postgres, sorted newest first."""
        if not (self.ticket_repo and self.external_repo):
            raise RuntimeError(
                "Postgres repositories not initialized for ticket activity feed."
            )

        ticket = await self.ticket_repo.get_ticket_by_id(ticket_id)
        if not ticket:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Ticket not found.",
            )

        raw_mongo_events = await self.mongo_repo.get_ticket_events(ticket_id)
        external_activities = await self.external_repo.get_by_ticket_key(
            ticket.ticket_key
        )

        items = []

        # Filter and parse Mongo domain events
        for raw_event in raw_mongo_events:
            event = MongoEventDocument.model_validate(raw_event)
            if event.event_type not in ALLOWED_TICKET_EVENT_TYPES:
                continue

            payload = event.payload or {}

            if event.event_type == EventType.TICKET_BULK_UPDATED:
                items_list = payload.pop("items", [])

                target_item = None
                for item in items_list:
                    if isinstance(item, dict) and str(
                        item.get("ticket_id") == str(ticket_id)
                    ):
                        target_item = item

                if not target_item:
                    continue

                payload = {**payload, **target_item}

            items.append(
                TicketActivityItem(
                    id=str(raw_event.get("id", raw_event.get("_id", ""))),
                    event_type=event.event_type,
                    actor_id=event.actor_id,
                    title=payload.get("title") or event.event_type,
                    body=payload.get("body") or "",
                    occurred_at=_to_utc(event.occurred_at),
                    payload=payload,
                )
            )

        # Format external activities (Git commits, PRs, MRs)
        for ext in external_activities:
            url = ext.commit_url
            source = ext.source.capitalize()
            location = ext.location.replace("_", " ").lower()

            external_payload = TicketExternalPayloadSchema(
                source=ext.source,
                location=ext.location,
                commit_sha=ext.commit_sha,
                commit_message=ext.commit_message,
            )

            items.append(
                TicketActivityItem(
                    id=str(ext.id),
                    event_type=f"{ext.source}.{ext.location}",
                    actor_id=None,
                    title=f"Mentioned in {source}",
                    body=f"Mentioned in {source} {location}: {url}",
                    occurred_at=_to_utc(ext.occurred_at),
                    external_url=url,
                    payload=external_payload.model_dump(),
                )
            )

        # Sort all items descending by timestamp and slice pagination
        items.sort(key=lambda x: x.occurred_at, reverse=True)

        return PaginatedTicketActivityResponse(
            ticket_id=ticket.ticket_id,
            ticket_key=ticket.ticket_key,
            total=len(items),
            limit=limit,
            skip=skip,
            items=items[skip : skip + limit],
        )
