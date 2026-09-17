import uuid

from pydantic import BaseModel, ConfigDict


class SprintVelocityItemSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    sprint_id: uuid.UUID
    sprint_name: str
    completed_points: int
