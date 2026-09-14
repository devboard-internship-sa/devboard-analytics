from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.config.internal import verify_internal_service_key
from app.config.settings import settings
from app.infrastructure.mongo.connection import (
    close_mongo_connection,
    connect_to_mongo,
    get_mongo_db,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await connect_to_mongo()
    yield

    await close_mongo_connection()


app = FastAPI(title="DevBoard Analytics", lifespan=lifespan)

origins = [settings.DEVBOARD_ISSUE_TRACKER_URL]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", dependencies=[Depends(verify_internal_service_key)])
def read_root():
    return {"message": "DevBoard Analytics Microservice Running"}


@app.get("/api/health/mongo")
async def mongo_health(db: AsyncIOMotorDatabase = Depends(get_mongo_db)):
    await db.command("ping")
    return {"status": "ok", "database": db.name}
