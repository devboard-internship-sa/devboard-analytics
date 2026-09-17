from typing import Any, Dict

import redis
from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from motor.motor_asyncio import AsyncIOMotorDatabase
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config.internal import verify_internal_service_key
from app.infrastructure.mongo.connection import get_mongo_db
from app.infrastructure.postgres.connection import get_postgres_db
from app.infrastructure.redis.dependency import get_redis_client

router = APIRouter(
    prefix="/api/health",
    tags=["Health"],
    dependencies=[Depends(verify_internal_service_key)],
)


@router.get("/")
async def overall_health(
    mongo_db: AsyncIOMotorDatabase = Depends(get_mongo_db),
    postgres_session: AsyncSession = Depends(get_postgres_db),
    redis_client: redis.Redis = Depends(get_redis_client),
) -> Dict[str, Any]:
    """Aggregates health checks for Mongo, Postgres, and Redis."""
    results = {}
    is_healthy = True

    try:
        await mongo_db.command("ping")
        results["mongo"] = {"status": "ok"}
    except Exception as exc:
        is_healthy = False
        results["mongo"] = {"status": "error", "detail": str(exc)}

    try:
        await postgres_session.execute(text("SELECT 1"))
        results["postgres"] = {"status": "ok"}
    except Exception as exc:
        is_healthy = False
        results["postgres"] = {"status": "error", "detail": str(exc)}

    try:
        redis_client.ping()

        results["redis"] = {"status": "ok"}
    except Exception as exc:
        is_healthy = False
        results["redis"] = {"status": "error", "detail": str(exc)}

    if is_healthy:
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={"status": "ok", "checks": results},
        )
    else:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "degraded", "checks": results},
        )


@router.get("/mongo/")
async def mongo_health(
    db: AsyncIOMotorDatabase = Depends(get_mongo_db),
) -> Dict[str, Any]:
    """Checks MongoDB connectivity via ping."""
    try:
        await db.command("ping")
        return {"status": "ok", "database": db.name}
    except Exception as exc:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "error", "detail": str(exc)},
        )


@router.get("/postgres/")
async def postgres_health(
    session: AsyncSession = Depends(get_postgres_db),
) -> Dict[str, Any]:
    """Checks PostgreSQL connectivity via SELECT 1."""
    try:
        await session.execute(text("SELECT 1"))
        return {"status": "ok", "database": "postgresql"}
    except Exception as exc:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "error", "detail": str(exc)},
        )


@router.get("/redis/")
def redis_health(
    r: redis.Redis = Depends(get_redis_client),
) -> Dict[str, Any]:
    """Checks Redis connectivity via PING."""
    try:
        r.ping()
        return {"status": "ok", "service": "redis"}
    except Exception as exc:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "error", "detail": str(exc)},
        )
