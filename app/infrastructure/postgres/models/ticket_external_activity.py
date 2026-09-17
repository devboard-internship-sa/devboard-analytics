import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.postgres.connection import Base


class TicketExternalActivity(Base):
    __tablename__ = "ticket_external_activity"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    ticket_key: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=True, index=True
    )
    team_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=True, index=True
    )

    source: Mapped[str] = mapped_column(String(30), nullable=False)
    delivery_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)

    location: Mapped[str] = mapped_column(String(30), nullable=False)
    commit_sha: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    commit_message: Mapped[str] = mapped_column(Text, nullable=False)
    commit_url: Mapped[str] = mapped_column(Text, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )

    __table_args__ = (
        UniqueConstraint(
            "delivery_id",
            "ticket_key",
            "commit_url",
            name="uq_ticket_external_activity_delivery",
        ),
    )
