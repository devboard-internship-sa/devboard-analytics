import uuid
from contextlib import asynccontextmanager
from datetime import date
from typing import Optional

import httpx
from mcp.server import MCPServer

from app.config.settings import settings
from app.infrastructure.postgres.connection import AsyncSessionLocal
from app.services.reports_service import ReportsService

mcp = MCPServer("DevBoard Analytics")


@asynccontextmanager
async def get_service():
    async with AsyncSessionLocal() as session:
        try:
            yield ReportsService(session)
            await session.commit()
        except Exception:
            await session.rollback()
            raise


@mcp.tool()
async def get_burndown_report(project_id: str, sprint_id: str) -> dict:
    """Returns daily remaining vs ideal points for a sprint burndown chart.
    Use when the user asks about sprint progress, burndown, or remaining work."""
    async with get_service() as service:
        result = await service.get_burndown_report(
            uuid.UUID(project_id), uuid.UUID(sprint_id)
        )
        return result.model_dump(mode="json")


@mcp.tool()
async def get_velocity_report(
    project_id: str, sprint_id: Optional[str] = None, limit: int = 10
) -> dict:
    """Returns completed story points per sprint.
    Use when the user asks about team velocity, throughput, or sprint
    performance over time."""
    async with get_service() as service:
        items, total = await service.get_velocity_report(
            project_id=uuid.UUID(project_id),
            sprint_id=uuid.UUID(sprint_id) if sprint_id else None,
            limit=limit,
        )
        return {
            "items": [item.model_dump(mode="json") for item in items],
            "total": total,
        }


@mcp.tool()
async def get_project_summary(project_id: str) -> dict:
    """Returns last 7 days of daily ticket counts (todo, in progress, done) and
    points completed.
    Use when the user asks for a project overview or recent status."""
    async with get_service() as service:
        result = await service.get_project_summary_report(uuid.UUID(project_id))
        return {"days": [r.model_dump(mode="json") for r in result]}


@mcp.tool()
async def get_activity_report(
    project_id: str,
    user_id: Optional[str] = None,
    since: Optional[date] = None,
    until: Optional[date] = None,
) -> dict:
    """Returns tickets created/completed and comments added per user.
    Use when the user asks about individual contributions or team activity.
    Dates are ISO format: YYYY-MM-DD."""
    async with get_service() as service:
        result = await service.get_activity_report(
            project_id=uuid.UUID(project_id),
            user_id=uuid.UUID(user_id) if user_id else None,
            since=date.fromisoformat(since) if since else None,
            until=date.fromisoformat(until) if until else None,
        )
        return result.model_dump(mode="json")


@mcp.tool()
async def get_project_members(project_id: str) -> dict:
    """Returns all members of a project with their names.
    Use to resolve user IDs to names when showing activity or contributions."""
    async with httpx.AsyncClient() as client:
        response = await client.get(
            f"{settings.DEVBOARD_ISSUE_TRACKER_URL}/api/projects/{project_id}/members/internal/",
            headers={
                "X-Internal-Service-Key": settings.INTERNAL_SERVICE_SECRET.get_secret_value()
            },
        )
        response.raise_for_status()
        members = response.json()
        return {m["id"]: m["name"] for m in members}
