import uuid
from datetime import date

from sqlalchemy import Date, Integer, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.postgres.connection import Base


class UserActivitySummary(Base):
    __tablename__ = "user_activity_summary"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    team_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    activity_date: Mapped[date] = mapped_column(Date, nullable=False)

    tickets_created: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tickets_completed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    comments_added: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    story_points_completed: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    __table_args__ = (
        UniqueConstraint(
            "user_id", "project_id", "activity_date", name="uq_user_daily_activity"
        ),
    )
