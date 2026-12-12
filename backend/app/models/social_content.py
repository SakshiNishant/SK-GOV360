from datetime import datetime
from uuid import UUID
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base

class ContentDraft(Base):
    __tablename__ = "content_drafts"
    __table_args__ = (
        CheckConstraint("status IN ('draft','in_review','approved','rejected','withdrawn')", name="ck_content_drafts_status"),
        CheckConstraint("content_type IN ('post','story','reel','carousel','video_script','press_note')", name="ck_content_drafts_type"),
        CheckConstraint("platform IN ('facebook','instagram','x','youtube','whatsapp','print','generic')", name="ck_content_drafts_platform"),
        CheckConstraint("language IN ('mr','hi','en')", name="ck_content_drafts_language"),
        CheckConstraint("current_version >= 1 AND (approved_version IS NULL OR approved_version <= current_version)", name="ck_content_drafts_version_bounds"),
        CheckConstraint("(status = 'approved' AND approved_version = current_version) OR (status <> 'approved' AND approved_version IS NULL)", name="ck_content_drafts_approval_state"),
        Index("ix_content_drafts_scope_status_updated", "constituency_id","status","updated_at"),
        {"schema":"research"},
    )
    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    content_type: Mapped[str] = mapped_column(String(24), nullable=False)
    platform: Mapped[str] = mapped_column(String(24), nullable=False, server_default=text("'generic'"))
    language: Mapped[str] = mapped_column(String(2), nullable=False, server_default=text("'mr'"))
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default=text("'draft'"))
    constituency_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("constituency.constituencies.id", ondelete="RESTRICT"), nullable=False)
    created_by_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False)
    current_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    approved_version: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())

class ContentVersion(Base):
    __tablename__ = "content_versions"
    __table_args__ = (
        UniqueConstraint("draft_id","version",name="uq_content_versions_draft_version"),
        CheckConstraint("version >= 1 AND length(trim(body)) > 0", name="ck_content_versions_body"),
        {"schema":"research"},
    )
    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    draft_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("research.content_drafts.id", ondelete="RESTRICT"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_by_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

class ContentApproval(Base):
    __tablename__ = "content_approvals"
    __table_args__ = (
        UniqueConstraint("draft_id","version","reviewed_by_id",name="uq_content_approvals_reviewer_version"),
        CheckConstraint("decision IN ('approved','rejected') AND length(trim(rationale)) >= 10", name="ck_content_approvals_decision"),
        {"schema":"research"},
    )
    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    draft_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("research.content_drafts.id", ondelete="RESTRICT"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    decision: Mapped[str] = mapped_column(String(12), nullable=False)
    rationale: Mapped[str] = mapped_column(String(1000), nullable=False)
    reviewed_by_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
