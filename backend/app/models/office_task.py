from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class OfficeTask(Base):
    __tablename__ = "office_tasks"
    __table_args__ = (
        CheckConstraint("length(trim(title)) > 0", name="ck_office_tasks_title_nonempty"),
        CheckConstraint("priority IN ('low', 'normal', 'high', 'urgent')", name="ck_office_tasks_priority"),
        CheckConstraint("status IN ('open', 'in_progress', 'blocked', 'completed', 'closed', 'cancelled')", name="ck_office_tasks_status"),
        CheckConstraint("office_id IS NULL OR department_id IS NOT NULL", name="ck_office_tasks_office_requires_department"),
        ForeignKeyConstraint(
            ["constituency_id", "area_id"],
            ["constituency.areas.constituency_id", "constituency.areas.id"],
            name="fk_office_tasks_area_in_constituency",
        ),
        Index("ix_office_tasks_scope_status_due", "constituency_id", "department_id", "office_id", "status", "due_at"),
        Index("ix_office_tasks_assignee_status_due", "assigned_to_id", "status", "due_at"),
        Index("ix_office_tasks_creator_created", "created_by_id", "created_at"),
        {"schema": "coordination"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    constituency_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("constituency.constituencies.id", ondelete="RESTRICT"), nullable=False)
    area_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    department_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("coordination.departments.id", ondelete="RESTRICT"))
    office_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("coordination.department_offices.id", ondelete="RESTRICT"))
    assigned_to_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"))
    created_by_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False)
    priority: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'normal'"))
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'open'"))
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())


class OfficeTaskStatusHistory(Base):
    __tablename__ = "office_task_status_history"
    __table_args__ = (
        CheckConstraint("to_status IN ('open', 'in_progress', 'blocked', 'completed', 'closed', 'cancelled')", name="ck_office_task_history_to_status"),
        CheckConstraint("from_status IS NULL OR from_status IN ('open', 'in_progress', 'blocked', 'completed', 'closed', 'cancelled')", name="ck_office_task_history_from_status"),
        Index("ix_office_task_status_history_task_created", "task_id", "created_at"),
        {"schema": "coordination"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    task_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("coordination.office_tasks.id", ondelete="RESTRICT"), nullable=False)
    actor_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(20))
    to_status: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class OfficeTaskAssignmentHistory(Base):
    __tablename__ = "office_task_assignment_history"
    __table_args__ = (
        Index("ix_office_task_assignment_history_task_created", "task_id", "created_at"),
        {"schema": "coordination"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    task_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("coordination.office_tasks.id", ondelete="RESTRICT"), nullable=False)
    actor_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False)
    from_user_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"))
    to_user_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class OfficeTaskDocument(Base):
    __tablename__ = "office_task_documents"
    __table_args__ = (
        UniqueConstraint("task_id", "document_id", name="uq_office_task_documents_task_document"),
        Index("ix_office_task_documents_task", "task_id"),
        {"schema": "coordination"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    task_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("coordination.office_tasks.id", ondelete="RESTRICT"), nullable=False)
    document_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("knowledge.documents.id", ondelete="RESTRICT"), nullable=False)
    added_by_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
