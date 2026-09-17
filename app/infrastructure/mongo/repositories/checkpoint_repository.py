from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase


class CheckpointRepository:
    def __init__(self, db: AsyncIOMotorDatabase):
        self.collection = db["checkpoints"]

    async def get_last_processed_id(
        self, checkpoint_id: str = "postgres_checkpoint"
    ) -> ObjectId | None:
        doc = await self.collection.find_one({"_id": checkpoint_id})
        return doc.get("last_processed_id") if doc else None

    async def update_checkpoint(
        self, last_id: ObjectId, checkpoint_id: str = "postgres_checkpoint"
    ) -> None:
        await self.collection.update_one(
            {"_id": checkpoint_id},
            {"$set": {"last_processed_id": last_id}},
            upsert=True,
        )

    async def reset_checkpoint(
        self, checkpoint_id: str = "postgres_checkpoint"
    ) -> None:
        """Deletes the checkpoint tracking progress for Postgres replay."""
        await self.collection.delete_one({"_id": checkpoint_id})
