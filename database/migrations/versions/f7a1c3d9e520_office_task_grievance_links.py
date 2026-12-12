"""Link an operational office task to a grievance without copying case data.

Revision ID: f7a1c3d9e520
Revises: f5d8c2a91b40
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "f7a1c3d9e520"
down_revision = "f5d8c2a91b40"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "office_task_grievance_links",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("task_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("grievance_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("added_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("task_id", "grievance_id", name="uq_office_task_grievance_links_task_grievance"),
        sa.ForeignKeyConstraint(["task_id"], ["coordination.office_tasks.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["grievance_id"], ["grievances.grievances.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["added_by_id"], ["core.users.id"], ondelete="RESTRICT"),
        schema="coordination",
    )
    op.create_index(
        "ix_office_task_grievance_links_grievance",
        "office_task_grievance_links",
        ["grievance_id"],
        schema="coordination",
    )
    op.execute("DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sk_gov360_app') THEN RAISE EXCEPTION 'Required database role sk_gov360_app does not exist'; END IF; END $$;")
    op.execute("GRANT SELECT, INSERT, DELETE ON TABLE coordination.office_task_grievance_links TO sk_gov360_app")


def downgrade() -> None:
    op.execute("REVOKE SELECT, INSERT, DELETE ON TABLE coordination.office_task_grievance_links FROM sk_gov360_app")
    op.drop_index("ix_office_task_grievance_links_grievance", table_name="office_task_grievance_links", schema="coordination")
    op.drop_table("office_task_grievance_links", schema="coordination")
