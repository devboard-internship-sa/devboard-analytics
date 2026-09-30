from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config.internal import verify_internal_service_key
from app.config.settings import settings
from app.infrastructure.mongo.connection import (
    close_mongo_connection,
    connect_to_mongo,
)
from app.infrastructure.postgres.connection import close_postgres_connection
from app.routers.activity import router as activity_router
from app.routers.chat import router as chat_router
from app.routers.health import router as health_router
from app.routers.reports import router as reports_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    await connect_to_mongo()
    yield

    await close_mongo_connection()
    await close_postgres_connection()


app = FastAPI(title="DevBoard Analytics", lifespan=lifespan)

origins = [settings.DEVBOARD_ISSUE_TRACKER_URL]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(health_router)
app.include_router(reports_router)
app.include_router(activity_router)
app.include_router(chat_router)


@app.get("/", dependencies=[Depends(verify_internal_service_key)])
def read_root():
    return {"message": "DevBoard Analytics Microservice Running"}
