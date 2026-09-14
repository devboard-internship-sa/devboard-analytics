from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class MongoEventDocument(BaseModel):
    stream_entry_id: Optional[str] = Field(default=None)
    event_type: str
    source: str = Field(default="core")
    team_id: Optional[str] = Field(default=None)
    project_id: Optional[str] = Field(default=None)
    actor_id: Optional[str] = Field(default=None)
    recipient_ids: List[str] = Field(default_factory=list)
    ticket_ids: List[str] = Field(default_factory=list)
    ticket_keys: List[str] = Field(default_factory=list)
    occurred_at: datetime
    received_at: datetime
    payload: Dict[str, Any]

    def to_mongo(self) -> Dict[str, Any]:
        return self.model_dump()
