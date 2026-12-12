from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, func, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class OfficeTaskFollowUp(Base):
    __tablename__ = "office_task_follow_ups"
    __table_args__ = (
        CheckConstraint("status IN ('open', 'completed', 'cancelled')", name="ck_office_task_follow_ups_status"),
        Index("ix_office_task_follow_ups_task_status_due", "task_id", "status", "due_at"),
        Index("ix_office_task_follow_ups_assignee_status_due", "assigned_to_id", "status", "due_at"),
        {"schema": "coordination"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    task_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("coordination.office_tasks.id", ondelete="RESTRICT"), nullable=False)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    assigned_to_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"))
    created_by_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default=text("'open'"))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())
