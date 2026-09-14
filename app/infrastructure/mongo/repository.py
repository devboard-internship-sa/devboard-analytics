from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo.results import InsertOneResult

from app.schemas.mongo_event import MongoEventDocument


class MongoEventsRepository:
    def __init__(self, db: AsyncIOMotorDatabase):
        self.collection = db["events"]

    async def insert_event(self, event_doc: MongoEventDocument) -> InsertOneResult:
        """Asynchronously inserts a raw event document into MongoDB."""
        return await self.collection.insert_one(event_doc.to_mongo())
