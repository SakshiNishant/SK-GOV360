from datetime import datetime
from uuid import UUID
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, Integer, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base

class IssueRecord(Base):
    __tablename__ = "issue_records"
    __table_args__ = (
        CheckConstraint("length(trim(title)) > 0", name="ck_issue_records_title_nonempty"),
        CheckConstraint("status IN ('new','triage','under_review','confirmed','action_required','monitoring','resolved','dismissed')", name="ck_issue_records_status"),
        CheckConstraint("priority IN ('low','normal','high','critical')", name="ck_issue_records_priority"),
        CheckConstraint("classification IN ('internal','confidential','restricted')", name="ck_issue_records_classification"),
        ForeignKeyConstraint(["constituency_id", "area_id"], ["constituency.areas.constituency_id", "constituency.areas.id"], name="fk_issue_records_area_scope", ondelete="RESTRICT"),
        Index("ix_issue_records_scope_status_updated", "constituency_id", "area_id", "status", "updated_at"),
        Index("ix_issue_records_priority_status", "priority", "status", "updated_at"),
        {"schema": "research"},
    )
    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    issue_type: Mapped[str] = mapped_column(String(60), nullable=False, server_default=text("'unclassified'"))
    status: Mapped[str] = mapped_column(String(24), nullable=False, server_default=text("'new'"))
    priority: Mapped[str] = mapped_column(String(16), nullable=False, server_default=text("'normal'"))
    classification: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'internal'"))
    constituency_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("constituency.constituencies.id", ondelete="RESTRICT"), nullable=False)
    area_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    owner_department_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("coordination.departments.id", ondelete="RESTRICT"))
    created_by_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False)
    updated_by_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())

class IssueObservation(Base):
    __tablename__ = "issue_observations"
    __table_args__ = (
        CheckConstraint("observation_kind IN ('reported_claim','official_statement','field_observation','media_report','administrative_update','counter_evidence','other')", name="ck_issue_observations_kind"),
        CheckConstraint("assessment IN ('unreviewed','corroborates','contradicts','context_only','unsubstantiated','withdrawn')", name="ck_issue_observations_assessment"),
        Index("ix_issue_observations_issue_created", "issue_id", "created_at"),
        {"schema": "research"},
    )
    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    issue_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("research.issue_records.id", ondelete="RESTRICT"), nullable=False)
    observation_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    claim_text: Mapped[str] = mapped_column(Text, nullable=False)
    assessment: Mapped[str] = mapped_column(String(24), nullable=False, server_default=text("'unreviewed'"))
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, server_default=text("'manual'"))
    source_record_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    created_by_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False)
    reviewed_by_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_reason_code: Mapped[str | None] = mapped_column(String(60))
    review_rationale: Mapped[str | None] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

class IssueEvidenceLink(Base):
    __tablename__ = "issue_evidence_links"
    __table_args__ = (
        CheckConstraint("relationship IN ('supports','contradicts','context','official_record','duplicate')", name="ck_issue_evidence_relationship"),
        CheckConstraint("(news_item_id IS NOT NULL AND document_id IS NULL) OR (news_item_id IS NULL AND document_id IS NOT NULL)", name="ck_issue_evidence_exactly_one_target"),
        Index("uq_issue_evidence_news_item", "issue_id", "news_item_id", unique=True, postgresql_where=text("news_item_id IS NOT NULL")),
        Index("uq_issue_evidence_document", "issue_id", "document_id", unique=True, postgresql_where=text("document_id IS NOT NULL")),
        Index("ix_issue_evidence_issue", "issue_id"),
        {"schema": "research"},
    )
    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    issue_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("research.issue_records.id", ondelete="RESTRICT"), nullable=False)
    observation_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("research.issue_observations.id", ondelete="RESTRICT"))
    news_item_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("research.news_items.id", ondelete="RESTRICT"))
    document_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("knowledge.documents.id", ondelete="RESTRICT"))
    relationship: Mapped[str] = mapped_column(String(24), nullable=False)
    added_by_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

class IssueStatusHistory(Base):
    __tablename__ = "issue_status_history"
    __table_args__ = (Index("ix_issue_status_history_issue_created", "issue_id", "created_at"), {"schema": "research"})
    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    issue_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("research.issue_records.id", ondelete="RESTRICT"), nullable=False)
    actor_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(24))
    to_status: Mapped[str] = mapped_column(String(24), nullable=False)
    reason_code: Mapped[str] = mapped_column(String(60), nullable=False)
    rationale: Mapped[str] = mapped_column(String(1000), nullable=False)
    request_id: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class IssueTaskLink(Base):
    __tablename__ = "issue_task_links"
    __table_args__ = (
        UniqueConstraint("issue_id", "task_id", name="uq_issue_task_links_issue_task"),
        Index("ix_issue_task_links_issue", "issue_id"),
        {"schema": "research"},
    )
    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    issue_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("research.issue_records.id", ondelete="RESTRICT"), nullable=False)
    task_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("coordination.office_tasks.id", ondelete="RESTRICT"), nullable=False)
    added_by_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
