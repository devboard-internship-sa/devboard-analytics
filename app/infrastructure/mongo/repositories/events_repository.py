import uuid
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

    async def get_project_events(
        self, project_id: uuid.UUID | str, limit: int = 20, skip: int = 0
    ) -> List[Dict[str, Any]]:
        """
        Fetches paginated events for a specific project sorted most recent first.
        """
        query = {"project_id": str(project_id)}

        cursor = (
            self.collection.find(query).sort("occurred_at", -1).skip(skip).limit(limit)
        )

        documents = await cursor.to_list(length=limit)

        for doc in documents:
            if "_id" in doc:
                doc["id"] = str(doc.pop("_id"))

        return documents

    async def count_project_events(self, project_id: uuid.UUID | str) -> int:
        """Returns the total number of events recorded for a project."""
        return await self.collection.count_documents({"project_id": str(project_id)})

    async def get_ticket_events(
        self, ticket_id: uuid.UUID | str
    ) -> List[Dict[str, Any]]:
        """Fetches all domain events associated with the given ticket ID."""
        cursor = self.collection.find({"ticket_ids": str(ticket_id)}).sort(
            "occurred_at", -1
        )
        documents = await cursor.to_list(length=None)

        for doc in documents:
            if "_id" in doc:
                doc["id"] = str(doc.pop("_id"))

        return documents
