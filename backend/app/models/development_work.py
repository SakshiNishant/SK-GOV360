from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, ForeignKeyConstraint, Index, Numeric, String, Text, UniqueConstraint, func, text, select
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, column_property, mapped_column

from app.db.base import Base
from app.models.constituency import Constituency
from app.models.office_task import OfficeTask


WORK_STATUSES = ("planned", "in_progress", "on_hold", "completed", "closed", "cancelled")
MILESTONE_STATUSES = ("pending", "in_progress", "completed", "skipped")


class DevelopmentWork(Base):
    __tablename__ = "development_works"
    __table_args__ = (
        CheckConstraint("length(trim(title)) > 0", name="ck_development_works_title_nonempty"),
        CheckConstraint("length(trim(category)) > 0", name="ck_development_works_category_nonempty"),
        CheckConstraint("progress_percent BETWEEN 0 AND 100", name="ck_development_works_progress_range"),
        CheckConstraint("status IN ('planned', 'in_progress', 'on_hold', 'completed', 'closed', 'cancelled')", name="ck_development_works_status"),
        CheckConstraint("estimated_cost IS NULL OR estimated_cost >= 0", name="ck_development_works_estimated_cost_nonnegative"),
        CheckConstraint("approved_budget IS NULL OR approved_budget >= 0", name="ck_development_works_approved_budget_nonnegative"),
        CheckConstraint("office_id IS NULL OR department_id IS NOT NULL", name="ck_development_works_office_requires_department"),
        CheckConstraint("actual_completion_date IS NULL OR start_date IS NULL OR actual_completion_date >= start_date", name="ck_development_works_completion_after_start"),
        CheckConstraint("expected_completion_date IS NULL OR start_date IS NULL OR expected_completion_date >= start_date", name="ck_development_works_expected_after_start"),
        CheckConstraint("status NOT IN ('completed', 'closed') OR (progress_percent = 100 AND actual_completion_date IS NOT NULL)", name="ck_development_works_completion_requirements"),
        CheckConstraint("financial_year IS NULL OR financial_year ~ '^[0-9]{4}-[0-9]{2}$'", name="ck_development_works_financial_year_format"),
        ForeignKeyConstraint(
            ["constituency_id", "area_id"],
            ["constituency.areas.constituency_id", "constituency.areas.id"],
            name="fk_development_works_area_in_constituency",
        ),
        Index("ix_development_works_scope_status_due", "constituency_id", "department_id", "office_id", "status", "expected_completion_date"),
        Index("ix_development_works_category_status", "category", "status"),
        Index("ix_development_works_creator_created", "created_by_id", "created_at"),
        {"schema": "development"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    location_description: Mapped[str | None] = mapped_column(String(500))
    constituency_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("constituency.constituencies.id", ondelete="RESTRICT"), nullable=False)
    area_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    department_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("coordination.departments.id", ondelete="RESTRICT"))
    office_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("coordination.department_offices.id", ondelete="RESTRICT"))
    created_by_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False)
    financial_year: Mapped[str | None] = mapped_column(String(9))
    estimated_cost: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    approved_budget: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    funding_source: Mapped[str | None] = mapped_column(String(200))
    start_date: Mapped[date | None] = mapped_column(Date)
    expected_completion_date: Mapped[date | None] = mapped_column(Date)
    actual_completion_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'planned'"))
    progress_percent: Mapped[int] = mapped_column(nullable=False, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())
    district: Mapped[str] = column_property(select(Constituency.district).where(Constituency.id == constituency_id).scalar_subquery())
    state: Mapped[str] = column_property(select(Constituency.state).where(Constituency.id == constituency_id).scalar_subquery())


class DevelopmentWorkStatusHistory(Base):
    __tablename__ = "development_work_status_history"
    __table_args__ = (
        CheckConstraint(f"to_status IN {WORK_STATUSES}", name="ck_development_work_history_to_status"),
        CheckConstraint(f"from_status IS NULL OR from_status IN {WORK_STATUSES}", name="ck_development_work_history_from_status"),
        Index("ix_development_work_status_history_work_created", "work_id", "created_at"),
        {"schema": "development"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    work_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("development.development_works.id", ondelete="RESTRICT"), nullable=False)
    actor_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(20))
    to_status: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class DevelopmentWorkProgressHistory(Base):
    __tablename__ = "development_work_progress_history"
    __table_args__ = (
        CheckConstraint("from_progress BETWEEN 0 AND 100", name="ck_development_work_progress_history_from_range"),
        CheckConstraint("to_progress BETWEEN 0 AND 100", name="ck_development_work_progress_history_to_range"),
        Index("ix_development_work_progress_history_work_created", "work_id", "created_at"),
        {"schema": "development"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    work_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("development.development_works.id", ondelete="RESTRICT"), nullable=False)
    actor_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False)
    from_progress: Mapped[int] = mapped_column(nullable=False)
    to_progress: Mapped[int] = mapped_column(nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class DevelopmentWorkMilestone(Base):
    __tablename__ = "development_work_milestones"
    __table_args__ = (
        CheckConstraint("length(trim(title)) > 0", name="ck_development_work_milestones_title_nonempty"),
        CheckConstraint("status IN ('pending', 'in_progress', 'completed', 'skipped')", name="ck_development_work_milestones_status"),
        CheckConstraint("completed_at IS NULL OR status = 'completed'", name="ck_development_work_milestones_completed_at"),
        Index("ix_development_work_milestones_work_due", "work_id", "due_date"),
        {"schema": "development"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    work_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("development.development_works.id", ondelete="RESTRICT"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    due_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'pending'"))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())


class DevelopmentWorkDocument(Base):
    __tablename__ = "development_work_documents"
    __table_args__ = (
        UniqueConstraint("work_id", "document_id", name="uq_development_work_documents_work_document"),
        Index("ix_development_work_documents_work", "work_id"),
        {"schema": "development"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    work_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("development.development_works.id", ondelete="RESTRICT"), nullable=False)
    document_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("knowledge.documents.id", ondelete="RESTRICT"), nullable=False)
    added_by_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class DevelopmentWorkTask(Base):
    __tablename__ = "development_work_tasks"
    __table_args__ = (
        UniqueConstraint("work_id", "task_id", name="uq_development_work_tasks_work_task"),
        Index("ix_development_work_tasks_work", "work_id"),
        {"schema": "development"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    work_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("development.development_works.id", ondelete="RESTRICT"), nullable=False)
    task_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("coordination.office_tasks.id", ondelete="RESTRICT"), nullable=False)
    linked_by_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
