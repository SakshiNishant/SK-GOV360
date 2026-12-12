"""Add human-managed, non-notifying Office Task follow-up records.

Revision ID: f8b2d4e6a910
Revises: f7a1c3d9e520
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "f8b2d4e6a910"
down_revision = "f7a1c3d9e520"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "office_task_follow_ups",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("task_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("assigned_to_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default=sa.text("'open'")),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('open', 'completed', 'cancelled')", name="ck_office_task_follow_ups_status"),
        sa.ForeignKeyConstraint(["task_id"], ["coordination.office_tasks.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["assigned_to_id"], ["core.users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["core.users.id"], ondelete="RESTRICT"),
        schema="coordination",
    )
    op.create_index(
        "ix_office_task_follow_ups_task_status_due",
        "office_task_follow_ups",
        ["task_id", "status", "due_at"],
        schema="coordination",
    )
    op.create_index(
        "ix_office_task_follow_ups_assignee_status_due",
        "office_task_follow_ups",
        ["assigned_to_id", "status", "due_at"],
        schema="coordination",
    )
    op.execute("DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sk_gov360_app') THEN RAISE EXCEPTION 'Required database role sk_gov360_app does not exist'; END IF; END $$;")
    op.execute("GRANT SELECT, INSERT, UPDATE ON TABLE coordination.office_task_follow_ups TO sk_gov360_app")


def downgrade() -> None:
    op.execute("REVOKE SELECT, INSERT, UPDATE ON TABLE coordination.office_task_follow_ups FROM sk_gov360_app")
    op.drop_index("ix_office_task_follow_ups_assignee_status_due", table_name="office_task_follow_ups", schema="coordination")
    op.drop_index("ix_office_task_follow_ups_task_status_due", table_name="office_task_follow_ups", schema="coordination")
    op.drop_table("office_task_follow_ups", schema="coordination")
