from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class NewsSource(Base):
    __tablename__ = "news_sources"
    __table_args__ = (
        CheckConstraint("source_type IN ('newspaper', 'digital_news', 'youtube', 'facebook', 'instagram', 'x', 'other')", name="ck_news_sources_type"),
        CheckConstraint("length(trim(name)) > 0", name="ck_news_sources_name_nonempty"),
        UniqueConstraint("source_type", "canonical_url", name="uq_news_sources_type_url"),
        Index("ix_news_sources_active_type", "is_active", "source_type"),
        {"schema": "research"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    source_type: Mapped[str] = mapped_column(String(24), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    canonical_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    language: Mapped[str] = mapped_column(String(8), nullable=False, server_default=text("'mr'"))
    is_active: Mapped[bool] = mapped_column(nullable=False, server_default=text("true"))
    created_by_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class NewsItem(Base):
    __tablename__ = "news_items"
    __table_args__ = (
        CheckConstraint("length(trim(headline)) > 0", name="ck_news_items_headline_nonempty"),
        CheckConstraint("language IN ('mr', 'hi', 'en', 'unknown')", name="ck_news_items_language"),
        CheckConstraint("status IN ('captured', 'reviewed', 'rejected')", name="ck_news_items_status"),
        UniqueConstraint("canonical_url", name="uq_news_items_canonical_url"),
        ForeignKeyConstraint(
            ["constituency_id", "area_id"],
            ["constituency.areas.constituency_id", "constituency.areas.id"],
            name="fk_news_items_area_in_constituency",
            ondelete="RESTRICT",
        ),
        Index("ix_news_items_scope_published", "constituency_id", "area_id", "published_at"),
        Index("ix_news_items_source_created", "source_id", "created_at"),
        {"schema": "research"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    source_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("research.news_sources.id", ondelete="RESTRICT"), nullable=False)
    canonical_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    headline: Mapped[str] = mapped_column(String(500), nullable=False)
    summary: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(8), nullable=False, server_default=text("'unknown'"))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    constituency_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("constituency.constituencies.id", ondelete="RESTRICT"), nullable=False)
    area_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default=text("'captured'"))
    captured_by_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
