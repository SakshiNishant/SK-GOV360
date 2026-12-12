from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class OfficeTaskGrievanceLink(Base):
    __tablename__ = "office_task_grievance_links"
    __table_args__ = (
        UniqueConstraint("task_id", "grievance_id", name="uq_office_task_grievance_links_task_grievance"),
        Index("ix_office_task_grievance_links_grievance", "grievance_id"),
        {"schema": "coordination"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    task_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("coordination.office_tasks.id", ondelete="RESTRICT"), nullable=False)
    grievance_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("grievances.grievances.id", ondelete="RESTRICT"), nullable=False)
    added_by_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
