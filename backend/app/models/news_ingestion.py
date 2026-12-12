"""Durable PostgreSQL queue and provenance records for RSS ingestion."""
from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index,
    Integer, String, UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class NewsIngestionJob(Base):
    __tablename__ = "news_ingestion_jobs"
    __table_args__ = (
        CheckConstraint("status IN ('queued', 'processing', 'completed', 'failed', 'cancelled')", name="ck_news_ingestion_jobs_status"),
        CheckConstraint("language IN ('mr', 'hi', 'en', 'unknown')", name="ck_news_ingestion_jobs_language"),
        CheckConstraint("attempts >= 0 AND max_attempts BETWEEN 1 AND 20 AND attempts <= max_attempts", name="ck_news_ingestion_jobs_attempts"),
        CheckConstraint("lease_generation >= 0", name="ck_news_ingestion_jobs_lease_generation"),
        CheckConstraint("length(trim(feed_url)) > 0", name="ck_news_ingestion_jobs_feed_url"),
        CheckConstraint("length(worker_id) <= 100", name="ck_news_ingestion_jobs_worker_id"),
        CheckConstraint("length(error_code) <= 100", name="ck_news_ingestion_jobs_error_code"),
        CheckConstraint("length(error_message) <= 500", name="ck_news_ingestion_jobs_error_message"),
        CheckConstraint("(status = 'processing' AND worker_id IS NOT NULL AND lease_expires_at IS NOT NULL AND heartbeat_at IS NOT NULL) OR (status <> 'processing' AND worker_id IS NULL AND lease_expires_at IS NULL AND heartbeat_at IS NULL)", name="ck_news_ingestion_jobs_lease_state"),
        CheckConstraint("(status IN ('completed', 'failed', 'cancelled') AND completed_at IS NOT NULL) OR (status IN ('queued', 'processing') AND completed_at IS NULL)", name="ck_news_ingestion_jobs_terminal_time"),
        ForeignKeyConstraint(
            ["constituency_id", "area_id"],
            ["constituency.areas.constituency_id", "constituency.areas.id"],
            name="fk_news_ingestion_jobs_area_in_constituency", ondelete="RESTRICT",
        ),
        Index("ix_news_ingestion_jobs_due", "next_retry_at", "created_at", "id", postgresql_where=text("status = 'queued'")),
        Index("ix_news_ingestion_jobs_expired", "lease_expires_at", "created_at", "id", postgresql_where=text("status = 'processing'")),
        Index("ix_news_ingestion_jobs_source_created", "source_id", "created_at"),
        Index("ix_news_ingestion_jobs_scope_status", "constituency_id", "status", "created_at"),
        {"schema": "research"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    source_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("research.news_sources.id", ondelete="RESTRICT"), nullable=False)
    feed_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    requested_by_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False)
    captured_by_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False)
    constituency_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("constituency.constituencies.id", ondelete="RESTRICT"), nullable=False)
    area_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    language: Mapped[str] = mapped_column(String(8), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default=text("'queued'"))
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("3"))
    lease_generation: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    worker_id: Mapped[str | None] = mapped_column(String(100))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(100))
    error_message: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())


class NewsFetchAttempt(Base):
    __tablename__ = "news_fetch_attempts"
    __table_args__ = (
        UniqueConstraint("job_id", "lease_generation", name="uq_news_fetch_attempts_job_generation"),
        CheckConstraint("lease_generation > 0", name="ck_news_fetch_attempts_lease_generation"),
        CheckConstraint("http_status = 200", name="ck_news_fetch_attempts_status"),
        CheckConstraint("redirect_count BETWEEN 0 AND 3", name="ck_news_fetch_attempts_redirect_count"),
        CheckConstraint("length(requested_url) <= 2048 AND length(final_url) <= 2048", name="ck_news_fetch_attempts_urls"),
        Index("ix_news_fetch_attempts_fetched_at", "fetched_at"),
        {"schema": "research"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    job_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("research.news_ingestion_jobs.id", ondelete="RESTRICT"), nullable=False)
    lease_generation: Mapped[int] = mapped_column(Integer, nullable=False)
    requested_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    final_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    http_status: Mapped[int] = mapped_column(Integer, nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    redirect_count: Mapped[int] = mapped_column(Integer, nullable=False)
    etag: Mapped[str | None] = mapped_column(String(1024))
    last_modified: Mapped[str | None] = mapped_column(String(1024))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class NewsItemObservation(Base):
    __tablename__ = "news_item_observations"
    __table_args__ = (
        UniqueConstraint("fetch_attempt_id", "canonical_url", name="uq_news_item_observations_attempt_url"),
        CheckConstraint("length(trim(canonical_url)) > 0 AND length(canonical_url) <= 2048", name="ck_news_item_observations_url_length"),
        Index("ix_news_item_observations_source_observed", "source_id", "observed_at"),
        Index("ix_news_item_observations_item_observed", "news_item_id", "observed_at"),
        {"schema": "research"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    fetch_attempt_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("research.news_fetch_attempts.id", ondelete="RESTRICT"), nullable=False)
    news_item_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("research.news_items.id", ondelete="RESTRICT"), nullable=False)
    source_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("research.news_sources.id", ondelete="RESTRICT"), nullable=False)
    canonical_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
