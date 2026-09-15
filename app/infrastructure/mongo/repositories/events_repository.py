from typing import Any, Dict, List

from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo.results import InsertOneResult

from app.schemas.mongo_event import MongoEventDocument


class MongoEventsRepository:
    def __init__(self, db: AsyncIOMotorDatabase):
        self.collection = db["events"]

    async def insert_event(self, event_doc: MongoEventDocument) -> InsertOneResult:
        """Asynchronously inserts a raw event document into MongoDB."""
        return await self.collection.insert_one(event_doc.to_mongo())

    async def get_events(
        self, last_processed_id: ObjectId, batch_size: int
    ) -> List[Dict[str, Any]]:
        """Fetch events from last checkpoint forward."""
        query = {}
        if last_processed_id:
            query["_id"] = {"$gt": last_processed_id}
        cursor = self.collection.find(query).sort("_id", 1).limit(batch_size)

        return await cursor.to_list(length=batch_size)
