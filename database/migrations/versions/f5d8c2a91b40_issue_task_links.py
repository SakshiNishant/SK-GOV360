"""Link issues to existing scoped office tasks without duplicating task data.

Revision ID: f5d8c2a91b40
Revises: e2c7b941a605
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
revision = "f5d8c2a91b40"
down_revision = "e2c7b941a605"
branch_labels = None
depends_on = None
def upgrade() -> None:
    op.create_table("issue_task_links",sa.Column("id",postgresql.UUID(as_uuid=True),primary_key=True,server_default=sa.text("gen_random_uuid()")),sa.Column("issue_id",postgresql.UUID(as_uuid=True),nullable=False),sa.Column("task_id",postgresql.UUID(as_uuid=True),nullable=False),sa.Column("added_by_id",postgresql.UUID(as_uuid=True),nullable=False),sa.Column("created_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),sa.UniqueConstraint("issue_id","task_id",name="uq_issue_task_links_issue_task"),sa.ForeignKeyConstraint(["issue_id"],["research.issue_records.id"],ondelete="RESTRICT"),sa.ForeignKeyConstraint(["task_id"],["coordination.office_tasks.id"],ondelete="RESTRICT"),sa.ForeignKeyConstraint(["added_by_id"],["core.users.id"],ondelete="RESTRICT"),schema="research")
    op.create_index("ix_issue_task_links_issue","issue_task_links",["issue_id"],schema="research")
    op.execute("DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sk_gov360_app') THEN RAISE EXCEPTION 'Required database role sk_gov360_app does not exist'; END IF; END $$;")
    op.execute("GRANT USAGE ON SCHEMA research TO sk_gov360_app")
    op.execute("GRANT SELECT, INSERT ON TABLE research.issue_task_links TO sk_gov360_app")
def downgrade() -> None:
    op.execute("REVOKE SELECT, INSERT ON TABLE research.issue_task_links FROM sk_gov360_app")
    op.drop_index("ix_issue_task_links_issue",table_name="issue_task_links",schema="research")
    op.drop_table("issue_task_links",schema="research")
