import uuid
from typing import Optional

from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.mongo.repositories import MongoEventsRepository
from app.infrastructure.postgres.repositories import (
    TicketExternalActivityRepository,
    TicketSnapshotRepository,
    TicketStatusHistoryRepository,
)
from app.schemas import (
    ActivityFeedItem,
    EventType,
    PaginatedActivityFeedResponse,
    PaginatedTicketActivityResponse,
    TicketActivityItem,
)


class ActivityFeedService:
    def __init__(
        self,
        mongo_db: Optional[AsyncIOMotorDatabase] = None,
        pg_session: Optional[AsyncSession] = None,
    ):
        self.mongo_repo = (
            MongoEventsRepository(mongo_db) if mongo_db is not None else None
        )
        self.ticket_repo = (
            TicketSnapshotRepository(pg_session) if pg_session is not None else None
        )
        self.status_repo = (
            TicketStatusHistoryRepository(pg_session)
            if pg_session is not None
            else None
        )
        self.external_repo = (
            TicketExternalActivityRepository(pg_session)
            if pg_session is not None
            else None
        )

    async def get_project_activity_feed(
        self,
        project_id: uuid.UUID,
        limit: int = 20,
        skip: int = 0,
    ) -> PaginatedActivityFeedResponse:
        """Fetches paginated project events from MongoDB and formats them into an
        activity feed."""
        if not self.mongo_repo:
            raise RuntimeError(
                "MongoDB repository not initialized for project activity feed."
            )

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
        """Returns ticket status transitions and external git activities sorted newest first."""

        if not (self.ticket_repo and self.status_repo and self.external_repo):
            raise RuntimeError(
                "Postgres repositories not initialized for ticket activity feed."
            )

        ticket = await self.ticket_repo.get_ticket_by_id(ticket_id)
        if not ticket:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Ticket not found.",
            )

        status_history = await self.status_repo.get_by_ticket_id(ticket_id)
        external_activities = await self.external_repo.get_by_ticket_key(
            ticket.ticket_key
        )

        items = []

        # Format status transitions
        for hist in status_history:
            from_st = hist.from_status or "none"
            to_st = hist.to_status
            items.append(
                TicketActivityItem(
                    id=str(hist.id),
                    event_type="ticket.status_changed",
                    title=f"Status changed to {to_st}",
                    body=f"Moved from {from_st} to {to_st}",
                    occurred_at=hist.changed_at,
                    payload={
                        "from_status": hist.from_status,
                        "to_status": hist.to_status,
                        "story_points": hist.story_points,
                        "sprint_id": str(hist.sprint_id) if hist.sprint_id else None,
                    },
                )
            )

        # Format external activities (Git commits, PRs, MRs)
        for ext in external_activities:
            url = ext.commit_url
            activity_type = (ext.activity_type or "git").replace("_", " ").title()

            # Construct message with the direct link embedded in the body
            body_parts = [f"Mentioned in {activity_type.lower()}"]
            if ext.commit_message:
                first_line = ext.commit_message.strip().splitlines()[0]
                body_parts.append(f'"{first_line}"')
            if url:
                body_parts.append(url)

            body = " — ".join(body_parts)

            items.append(
                TicketActivityItem(
                    id=str(ext.id),
                    event_type=ext.activity_type,
                    actor_id=None,
                    title=f"Mentioned in {activity_type}",
                    body=body,
                    occurred_at=ext.occurred_at,
                    external_url=url,
                    payload={
                        "commit_sha": ext.commit_sha,
                    },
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
