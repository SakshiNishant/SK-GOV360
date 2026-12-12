"""Create scoped Issue Monitoring records, observations and history.

Revision ID: b72e91a4c630
Revises: a91d7e4c2b60
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "b72e91a4c630"
down_revision = "a91d7e4c2b60"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "issue_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("issue_type", sa.String(60), nullable=False, server_default="unclassified"),
        sa.Column("status", sa.String(24), nullable=False, server_default="new"),
        sa.Column("priority", sa.String(16), nullable=False, server_default="normal"),
        sa.Column("classification", sa.String(20), nullable=False, server_default="internal"),
        sa.Column("constituency_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("area_id", postgresql.UUID(as_uuid=True)),
        sa.Column("owner_department_id", postgresql.UUID(as_uuid=True)),
        sa.Column("created_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("updated_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("length(trim(title)) > 0", name="ck_issue_records_title_nonempty"),
        sa.CheckConstraint("status IN ('new','triage','under_review','confirmed','action_required','monitoring','resolved','dismissed')", name="ck_issue_records_status"),
        sa.CheckConstraint("priority IN ('low','normal','high','critical')", name="ck_issue_records_priority"),
        sa.CheckConstraint("classification IN ('internal','confidential','restricted')", name="ck_issue_records_classification"),
        sa.CheckConstraint("version >= 1", name="ck_issue_records_version"),
        sa.ForeignKeyConstraint(["constituency_id"], ["constituency.constituencies.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["constituency_id", "area_id"], ["constituency.areas.constituency_id", "constituency.areas.id"], name="fk_issue_records_area_scope", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["owner_department_id"], ["coordination.departments.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["core.users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_id"], ["core.users.id"], ondelete="RESTRICT"),
        schema="research",
    )
    op.create_index("ix_issue_records_scope_status_updated", "issue_records", ["constituency_id","area_id","status","updated_at"], schema="research")
    op.create_index("ix_issue_records_priority_status", "issue_records", ["priority","status","updated_at"], schema="research")

    op.create_table(
        "issue_observations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("issue_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("observation_kind", sa.String(32), nullable=False),
        sa.Column("claim_text", sa.Text(), nullable=False),
        sa.Column("assessment", sa.String(24), nullable=False, server_default="unreviewed"),
        sa.Column("source_type", sa.String(32), nullable=False, server_default="manual"),
        sa.Column("source_record_id", postgresql.UUID(as_uuid=True)),
        sa.Column("created_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reviewed_by_id", postgresql.UUID(as_uuid=True)),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column("review_reason_code", sa.String(60)),
        sa.Column("review_rationale", sa.String(1000)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("observation_kind IN ('reported_claim','official_statement','field_observation','media_report','administrative_update','counter_evidence','other')", name="ck_issue_observations_kind"),
        sa.CheckConstraint("assessment IN ('unreviewed','corroborates','contradicts','context_only','unsubstantiated','withdrawn')", name="ck_issue_observations_assessment"),
        sa.CheckConstraint("(assessment = 'unreviewed' AND reviewed_by_id IS NULL AND reviewed_at IS NULL AND review_reason_code IS NULL AND review_rationale IS NULL) OR (assessment <> 'unreviewed' AND reviewed_by_id IS NOT NULL AND reviewed_at IS NOT NULL AND review_reason_code IS NOT NULL AND length(trim(review_rationale)) >= 10)", name="ck_issue_observations_review_complete"),
        sa.CheckConstraint("length(trim(claim_text)) > 0 AND length(claim_text) <= 10000", name="ck_issue_observations_claim_length"),
        sa.CheckConstraint("(source_type = 'manual' AND source_record_id IS NULL) OR (source_type IN ('news_item','document') AND source_record_id IS NOT NULL)", name="ck_issue_observations_source"),
        sa.ForeignKeyConstraint(["issue_id"], ["research.issue_records.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["core.users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reviewed_by_id"], ["core.users.id"], ondelete="RESTRICT"),
        schema="research",
    )
    op.create_index("ix_issue_observations_issue_created", "issue_observations", ["issue_id","created_at"], schema="research")

    op.create_table(
        "issue_evidence_links",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("issue_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("observation_id", postgresql.UUID(as_uuid=True)),
        sa.Column("news_item_id", postgresql.UUID(as_uuid=True)),
        sa.Column("document_id", postgresql.UUID(as_uuid=True)),
        sa.Column("relationship", sa.String(24), nullable=False),
        sa.Column("added_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("relationship IN ('supports','contradicts','context','official_record','duplicate')", name="ck_issue_evidence_relationship"),
        sa.CheckConstraint("(news_item_id IS NOT NULL AND document_id IS NULL) OR (news_item_id IS NULL AND document_id IS NOT NULL)", name="ck_issue_evidence_exactly_one_target"),
        sa.ForeignKeyConstraint(["issue_id"], ["research.issue_records.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["observation_id"], ["research.issue_observations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["news_item_id"], ["research.news_items.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["document_id"], ["knowledge.documents.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["added_by_id"], ["core.users.id"], ondelete="RESTRICT"),
        schema="research",
    )
    op.create_index("uq_issue_evidence_news_item", "issue_evidence_links", ["issue_id", "news_item_id"], unique=True, schema="research", postgresql_where=sa.text("news_item_id IS NOT NULL"))
    op.create_index("uq_issue_evidence_document", "issue_evidence_links", ["issue_id", "document_id"], unique=True, schema="research", postgresql_where=sa.text("document_id IS NOT NULL"))
    op.create_index("ix_issue_evidence_issue", "issue_evidence_links", ["issue_id"], schema="research")

    op.create_table(
        "issue_status_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("issue_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_status", sa.String(24)),
        sa.Column("to_status", sa.String(24), nullable=False),
        sa.Column("reason_code", sa.String(60), nullable=False),
        sa.Column("rationale", sa.String(1000), nullable=False),
        sa.Column("request_id", sa.String(100)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("to_status IN ('new','triage','under_review','confirmed','action_required','monitoring','resolved','dismissed')", name="ck_issue_status_history_to_status"),
        sa.CheckConstraint("length(trim(reason_code)) > 0 AND length(trim(rationale)) >= 10", name="ck_issue_status_history_reason"),
        sa.ForeignKeyConstraint(["issue_id"], ["research.issue_records.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["actor_id"], ["core.users.id"], ondelete="RESTRICT"),
        schema="research",
    )
    op.create_index("ix_issue_status_history_issue_created", "issue_status_history", ["issue_id","created_at"], schema="research")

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
    op.execute("GRANT SELECT, INSERT, UPDATE ON TABLE research.issue_records TO sk_gov360_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON TABLE research.issue_observations TO sk_gov360_app")
    op.execute("GRANT SELECT, INSERT ON TABLE research.issue_evidence_links TO sk_gov360_app")
    op.execute("GRANT SELECT, INSERT ON TABLE research.issue_status_history TO sk_gov360_app")


def downgrade() -> None:
    op.execute("REVOKE SELECT, INSERT ON TABLE research.issue_status_history FROM sk_gov360_app")
    op.drop_index("ix_issue_status_history_issue_created", table_name="issue_status_history", schema="research")
    op.drop_table("issue_status_history", schema="research")
    op.execute("REVOKE SELECT, INSERT ON TABLE research.issue_evidence_links FROM sk_gov360_app")
    op.drop_index("ix_issue_evidence_issue", table_name="issue_evidence_links", schema="research")
    op.drop_index("uq_issue_evidence_document", table_name="issue_evidence_links", schema="research")
    op.drop_index("uq_issue_evidence_news_item", table_name="issue_evidence_links", schema="research")
    op.drop_table("issue_evidence_links", schema="research")
    op.execute("REVOKE SELECT, INSERT, UPDATE ON TABLE research.issue_observations FROM sk_gov360_app")
    op.drop_index("ix_issue_observations_issue_created", table_name="issue_observations", schema="research")
    op.drop_table("issue_observations", schema="research")
    op.execute("REVOKE SELECT, INSERT, UPDATE ON TABLE research.issue_records FROM sk_gov360_app")
    op.drop_index("ix_issue_records_priority_status", table_name="issue_records", schema="research")
    op.drop_index("ix_issue_records_scope_status_updated", table_name="issue_records", schema="research")
    op.drop_table("issue_records", schema="research")
