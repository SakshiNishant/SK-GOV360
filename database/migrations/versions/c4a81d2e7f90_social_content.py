"""Create versioned social content drafts and human approval records.

Revision ID: c4a81d2e7f90
Revises: b72e91a4c630
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "c4a81d2e7f90"
down_revision = "b72e91a4c630"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.create_table("content_drafts",
        sa.Column("id",postgresql.UUID(as_uuid=True),primary_key=True,server_default=sa.text("gen_random_uuid()")),
        sa.Column("title",sa.String(240),nullable=False),sa.Column("content_type",sa.String(24),nullable=False),
        sa.Column("platform",sa.String(24),nullable=False,server_default="generic"),
        sa.Column("language",sa.String(2),nullable=False,server_default="mr"),
        sa.Column("status",sa.String(16),nullable=False,server_default="draft"),
        sa.Column("constituency_id",postgresql.UUID(as_uuid=True),nullable=False),
        sa.Column("created_by_id",postgresql.UUID(as_uuid=True),nullable=False),
        sa.Column("current_version",sa.Integer(),nullable=False,server_default="1"),
        sa.Column("approved_version",sa.Integer()),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        sa.Column("updated_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('draft','in_review','approved','rejected','withdrawn')",name="ck_content_drafts_status"),
        sa.CheckConstraint("content_type IN ('post','story','reel','carousel','video_script','press_note')",name="ck_content_drafts_type"),
        sa.CheckConstraint("platform IN ('facebook','instagram','x','youtube','whatsapp','print','generic')",name="ck_content_drafts_platform"),
        sa.CheckConstraint("language IN ('mr','hi','en')",name="ck_content_drafts_language"),
        sa.CheckConstraint("current_version >= 1 AND (approved_version IS NULL OR approved_version <= current_version)",name="ck_content_drafts_version_bounds"),
        sa.CheckConstraint("(status = 'approved' AND approved_version = current_version) OR (status <> 'approved' AND approved_version IS NULL)",name="ck_content_drafts_approval_state"),
        sa.CheckConstraint("length(trim(title)) > 0 AND current_version >= 1",name="ck_content_drafts_title_version"),
        sa.ForeignKeyConstraint(["constituency_id"],["constituency.constituencies.id"],ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"],["core.users.id"],ondelete="RESTRICT"),schema="research")
    op.create_index("ix_content_drafts_scope_status_updated","content_drafts",["constituency_id","status","updated_at"],schema="research")
    op.create_table("content_versions",
        sa.Column("id",postgresql.UUID(as_uuid=True),primary_key=True,server_default=sa.text("gen_random_uuid()")),
        sa.Column("draft_id",postgresql.UUID(as_uuid=True),nullable=False),sa.Column("version",sa.Integer(),nullable=False),
        sa.Column("body",sa.Text(),nullable=False),sa.Column("created_by_id",postgresql.UUID(as_uuid=True),nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        sa.UniqueConstraint("draft_id","version",name="uq_content_versions_draft_version"),
        sa.CheckConstraint("version >= 1 AND length(trim(body)) > 0",name="ck_content_versions_body"),
        sa.ForeignKeyConstraint(["draft_id"],["research.content_drafts.id"],ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"],["core.users.id"],ondelete="RESTRICT"),schema="research")
    op.create_table("content_approvals",
        sa.Column("id",postgresql.UUID(as_uuid=True),primary_key=True,server_default=sa.text("gen_random_uuid()")),
        sa.Column("draft_id",postgresql.UUID(as_uuid=True),nullable=False),sa.Column("version",sa.Integer(),nullable=False),
        sa.Column("decision",sa.String(12),nullable=False),sa.Column("rationale",sa.String(1000),nullable=False),
        sa.Column("reviewed_by_id",postgresql.UUID(as_uuid=True),nullable=False),
        sa.Column("reviewed_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        sa.UniqueConstraint("draft_id","version","reviewed_by_id",name="uq_content_approvals_reviewer_version"),
        sa.CheckConstraint("decision IN ('approved','rejected') AND length(trim(rationale)) >= 10",name="ck_content_approvals_decision"),
        sa.ForeignKeyConstraint(["draft_id"],["research.content_drafts.id"],ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reviewed_by_id"],["core.users.id"],ondelete="RESTRICT"),schema="research")
    op.execute("DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sk_gov360_app') THEN RAISE EXCEPTION 'Required database role sk_gov360_app does not exist'; END IF; END $$;")
    op.execute("GRANT USAGE ON SCHEMA research TO sk_gov360_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON TABLE research.content_drafts TO sk_gov360_app")
    op.execute("GRANT SELECT, INSERT ON TABLE research.content_versions TO sk_gov360_app")
    op.execute("GRANT SELECT, INSERT ON TABLE research.content_approvals TO sk_gov360_app")

def downgrade() -> None:
    op.execute("REVOKE SELECT, INSERT ON TABLE research.content_approvals FROM sk_gov360_app")
    op.drop_table("content_approvals",schema="research")
    op.execute("REVOKE SELECT, INSERT ON TABLE research.content_versions FROM sk_gov360_app")
    op.drop_table("content_versions",schema="research")
    op.execute("REVOKE SELECT, INSERT, UPDATE ON TABLE research.content_drafts FROM sk_gov360_app")
    op.drop_index("ix_content_drafts_scope_status_updated",table_name="content_drafts",schema="research")
    op.drop_table("content_drafts",schema="research")
