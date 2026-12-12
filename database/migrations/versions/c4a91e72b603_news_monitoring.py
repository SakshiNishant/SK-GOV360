"""Create scoped news source registry and captured news metadata.

Revision ID: c4a91e72b603
Revises: d89a3f174c22
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "c4a91e72b603"
down_revision = "d89a3f174c22"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS research")
    op.create_table(
        "news_sources",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("source_type", sa.String(24), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("canonical_url", sa.String(2048), nullable=False),
        sa.Column("language", sa.String(8), nullable=False, server_default="mr"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("source_type IN ('newspaper', 'digital_news', 'youtube', 'facebook', 'instagram', 'x', 'other')", name="ck_news_sources_type"),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_news_sources_name_nonempty"),
        sa.UniqueConstraint("source_type", "canonical_url", name="uq_news_sources_type_url"),
        sa.ForeignKeyConstraint(["created_by_id"], ["core.users.id"], ondelete="RESTRICT"),
        schema="research",
    )
    op.create_index("ix_news_sources_active_type", "news_sources", ["is_active", "source_type"], schema="research")
    op.create_table(
        "news_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("canonical_url", sa.String(2048), nullable=False),
        sa.Column("headline", sa.String(500), nullable=False),
        sa.Column("summary", sa.Text()),
        sa.Column("language", sa.String(8), nullable=False, server_default="unknown"),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("constituency_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("area_id", postgresql.UUID(as_uuid=True)),
        sa.Column("status", sa.String(16), nullable=False, server_default="captured"),
        sa.Column("captured_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("length(trim(headline)) > 0", name="ck_news_items_headline_nonempty"),
        sa.CheckConstraint("language IN ('mr', 'hi', 'en', 'unknown')", name="ck_news_items_language"),
        sa.CheckConstraint("status IN ('captured', 'reviewed', 'rejected')", name="ck_news_items_status"),
        sa.UniqueConstraint("canonical_url", name="uq_news_items_canonical_url"),
        sa.ForeignKeyConstraint(["source_id"], ["research.news_sources.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["constituency_id"], ["constituency.constituencies.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["captured_by_id"], ["core.users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["constituency_id", "area_id"], ["constituency.areas.constituency_id", "constituency.areas.id"], name="fk_news_items_area_in_constituency", ondelete="RESTRICT"),
        schema="research",
    )
    op.create_index("ix_news_items_scope_published", "news_items", ["constituency_id", "area_id", "published_at"], schema="research")
    op.create_index("ix_news_items_source_created", "news_items", ["source_id", "created_at"], schema="research")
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
    op.execute("GRANT SELECT, INSERT, UPDATE ON TABLE research.news_sources TO sk_gov360_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON TABLE research.news_items TO sk_gov360_app")


def downgrade() -> None:
    op.execute("REVOKE SELECT, INSERT, UPDATE ON TABLE research.news_items FROM sk_gov360_app")
    op.drop_index("ix_news_items_source_created", table_name="news_items", schema="research")
    op.drop_index("ix_news_items_scope_published", table_name="news_items", schema="research")
    op.drop_table("news_items", schema="research")
    op.execute("REVOKE SELECT, INSERT, UPDATE ON TABLE research.news_sources FROM sk_gov360_app")
    op.drop_index("ix_news_sources_active_type", table_name="news_sources", schema="research")
    op.drop_table("news_sources", schema="research")
