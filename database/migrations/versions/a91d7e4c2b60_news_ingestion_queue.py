"""Add durable PostgreSQL RSS ingestion queue and provenance.

Revision ID: a91d7e4c2b60
Revises: c4a91e72b603

The queue is PostgreSQL-native and uses FOR UPDATE SKIP LOCKED. This migration
is source-only until explicitly applied to an approved isolated database.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "a91d7e4c2b60"
down_revision = "c4a91e72b603"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "news_ingestion_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("feed_url", sa.String(2048), nullable=False),
        sa.Column("requested_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("captured_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("constituency_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("area_id", postgresql.UUID(as_uuid=True)),
        sa.Column("language", sa.String(8), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="queued"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("lease_generation", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("worker_id", sa.String(100)),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True)),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True)),
        sa.Column("next_retry_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("last_error_at", sa.DateTime(timezone=True)),
        sa.Column("error_code", sa.String(100)),
        sa.Column("error_message", sa.String(500)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('queued', 'processing', 'completed', 'failed', 'cancelled')", name="ck_news_ingestion_jobs_status"),
        sa.CheckConstraint("language IN ('mr', 'hi', 'en', 'unknown')", name="ck_news_ingestion_jobs_language"),
        sa.CheckConstraint("attempts >= 0 AND max_attempts BETWEEN 1 AND 20 AND attempts <= max_attempts", name="ck_news_ingestion_jobs_attempts"),
        sa.CheckConstraint("lease_generation >= 0", name="ck_news_ingestion_jobs_lease_generation"),
        sa.CheckConstraint("length(trim(feed_url)) > 0", name="ck_news_ingestion_jobs_feed_url"),
        sa.CheckConstraint("length(worker_id) <= 100", name="ck_news_ingestion_jobs_worker_id"),
        sa.CheckConstraint("length(error_code) <= 100", name="ck_news_ingestion_jobs_error_code"),
        sa.CheckConstraint("length(error_message) <= 500", name="ck_news_ingestion_jobs_error_message"),
        sa.CheckConstraint("(status = 'processing' AND worker_id IS NOT NULL AND lease_expires_at IS NOT NULL AND heartbeat_at IS NOT NULL) OR (status <> 'processing' AND worker_id IS NULL AND lease_expires_at IS NULL AND heartbeat_at IS NULL)", name="ck_news_ingestion_jobs_lease_state"),
        sa.CheckConstraint("(status IN ('completed', 'failed', 'cancelled') AND completed_at IS NOT NULL) OR (status IN ('queued', 'processing') AND completed_at IS NULL)", name="ck_news_ingestion_jobs_terminal_time"),
        sa.ForeignKeyConstraint(["source_id"], ["research.news_sources.id"], name="fk_news_ingestion_jobs_source", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["requested_by_id"], ["core.users.id"], name="fk_news_ingestion_jobs_requested_by", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["captured_by_id"], ["core.users.id"], name="fk_news_ingestion_jobs_captured_by", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["constituency_id"], ["constituency.constituencies.id"], name="fk_news_ingestion_jobs_constituency", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["constituency_id", "area_id"], ["constituency.areas.constituency_id", "constituency.areas.id"], name="fk_news_ingestion_jobs_area_in_constituency", ondelete="RESTRICT"),
        schema="research",
    )
    op.create_index("ix_news_ingestion_jobs_due", "news_ingestion_jobs", ["next_retry_at", "created_at", "id"], schema="research", postgresql_where=sa.text("status = 'queued'"))
    op.create_index("ix_news_ingestion_jobs_expired", "news_ingestion_jobs", ["lease_expires_at", "created_at", "id"], schema="research", postgresql_where=sa.text("status = 'processing'"))
    op.create_index("ix_news_ingestion_jobs_source_created", "news_ingestion_jobs", ["source_id", "created_at"], schema="research")
    op.create_index("ix_news_ingestion_jobs_scope_status", "news_ingestion_jobs", ["constituency_id", "status", "created_at"], schema="research")

    op.create_table(
        "news_fetch_attempts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("job_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("lease_generation", sa.Integer(), nullable=False),
        sa.Column("requested_url", sa.String(2048), nullable=False),
        sa.Column("final_url", sa.String(2048), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("http_status", sa.Integer(), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("redirect_count", sa.Integer(), nullable=False),
        sa.Column("etag", sa.String(1024)),
        sa.Column("last_modified", sa.String(1024)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("job_id", "lease_generation", name="uq_news_fetch_attempts_job_generation"),
        sa.CheckConstraint("lease_generation > 0", name="ck_news_fetch_attempts_lease_generation"),
        sa.CheckConstraint("http_status = 200", name="ck_news_fetch_attempts_status"),
        sa.CheckConstraint("redirect_count BETWEEN 0 AND 3", name="ck_news_fetch_attempts_redirect_count"),
        sa.CheckConstraint("length(requested_url) <= 2048 AND length(final_url) <= 2048", name="ck_news_fetch_attempts_urls"),
        sa.ForeignKeyConstraint(["job_id"], ["research.news_ingestion_jobs.id"], name="fk_news_fetch_attempts_job", ondelete="RESTRICT"),
        schema="research",
    )
    op.create_index("ix_news_fetch_attempts_fetched_at", "news_fetch_attempts", ["fetched_at"], schema="research")

    op.create_table(
        "news_item_observations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("fetch_attempt_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("news_item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("canonical_url", sa.String(2048), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("fetch_attempt_id", "canonical_url", name="uq_news_item_observations_attempt_url"),
        sa.CheckConstraint("length(trim(canonical_url)) > 0 AND length(canonical_url) <= 2048", name="ck_news_item_observations_url_length"),
        sa.ForeignKeyConstraint(["fetch_attempt_id"], ["research.news_fetch_attempts.id"], name="fk_news_item_observations_attempt", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["news_item_id"], ["research.news_items.id"], name="fk_news_item_observations_item", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["source_id"], ["research.news_sources.id"], name="fk_news_item_observations_source", ondelete="RESTRICT"),
        schema="research",
    )
    op.create_index("ix_news_item_observations_source_observed", "news_item_observations", ["source_id", "observed_at"], schema="research")
    op.create_index("ix_news_item_observations_item_observed", "news_item_observations", ["news_item_id", "observed_at"], schema="research")

    op.execute("""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sk_gov360_app') THEN
                RAISE EXCEPTION 'Required database role sk_gov360_app does not exist';
            END IF;
        END
        $$;
    """)
    op.execute("GRANT USAGE ON SCHEMA research TO sk_gov360_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON TABLE research.news_ingestion_jobs TO sk_gov360_app")
    op.execute("GRANT SELECT, INSERT ON TABLE research.news_fetch_attempts TO sk_gov360_app")
    op.execute("GRANT SELECT, INSERT ON TABLE research.news_item_observations TO sk_gov360_app")


def downgrade() -> None:
    op.execute("REVOKE SELECT, INSERT ON TABLE research.news_item_observations FROM sk_gov360_app")
    op.drop_index("ix_news_item_observations_item_observed", table_name="news_item_observations", schema="research")
    op.drop_index("ix_news_item_observations_source_observed", table_name="news_item_observations", schema="research")
    op.drop_table("news_item_observations", schema="research")
    op.execute("REVOKE SELECT, INSERT ON TABLE research.news_fetch_attempts FROM sk_gov360_app")
    op.drop_index("ix_news_fetch_attempts_fetched_at", table_name="news_fetch_attempts", schema="research")
    op.drop_table("news_fetch_attempts", schema="research")
    op.execute("REVOKE SELECT, INSERT, UPDATE ON TABLE research.news_ingestion_jobs FROM sk_gov360_app")
    op.drop_index("ix_news_ingestion_jobs_scope_status", table_name="news_ingestion_jobs", schema="research")
    op.drop_index("ix_news_ingestion_jobs_source_created", table_name="news_ingestion_jobs", schema="research")
    op.drop_index("ix_news_ingestion_jobs_expired", table_name="news_ingestion_jobs", schema="research")
    op.drop_index("ix_news_ingestion_jobs_due", table_name="news_ingestion_jobs", schema="research")
    op.drop_table("news_ingestion_jobs", schema="research")
