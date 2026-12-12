"""Create scoped office task lifecycle and status history.

Revision ID: f6b24a8d913e
Revises: d2f70c431a85
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "f6b24a8d913e"
down_revision = "d2f70c431a85"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS coordination")
    op.create_table(
        "office_tasks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("constituency_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("area_id", postgresql.UUID(as_uuid=True)),
        sa.Column("department_id", postgresql.UUID(as_uuid=True)),
        sa.Column("office_id", postgresql.UUID(as_uuid=True)),
        sa.Column("assigned_to_id", postgresql.UUID(as_uuid=True)),
        sa.Column("created_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("priority", sa.String(20), nullable=False, server_default="normal"),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column("due_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("length(trim(title)) > 0", name="ck_office_tasks_title_nonempty"),
        sa.CheckConstraint("priority IN ('low', 'normal', 'high', 'urgent')", name="ck_office_tasks_priority"),
        sa.CheckConstraint("status IN ('open', 'in_progress', 'blocked', 'completed', 'closed', 'cancelled')", name="ck_office_tasks_status"),
        sa.CheckConstraint("office_id IS NULL OR department_id IS NOT NULL", name="ck_office_tasks_office_requires_department"),
        sa.ForeignKeyConstraint(["constituency_id"], ["constituency.constituencies.id"], name="fk_office_tasks_constituency_id", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["constituency_id", "area_id"], ["constituency.areas.constituency_id", "constituency.areas.id"], name="fk_office_tasks_area_in_constituency"),
        sa.ForeignKeyConstraint(["department_id"], ["coordination.departments.id"], name="fk_office_tasks_department_id", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["office_id"], ["coordination.department_offices.id"], name="fk_office_tasks_office_id", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["assigned_to_id"], ["core.users.id"], name="fk_office_tasks_assigned_to_id", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["core.users.id"], name="fk_office_tasks_created_by_id", ondelete="RESTRICT"),
        schema="coordination",
    )
    op.create_index("ix_office_tasks_scope_status_due", "office_tasks",
                    ["constituency_id", "department_id", "office_id", "status", "due_at"], schema="coordination")
    op.create_index("ix_office_tasks_assignee_status_due", "office_tasks",
                    ["assigned_to_id", "status", "due_at"], schema="coordination")
    op.create_index("ix_office_tasks_creator_created", "office_tasks",
                    ["created_by_id", "created_at"], schema="coordination")
    op.create_table(
        "office_task_status_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("task_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_status", sa.String(20)),
        sa.Column("to_status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("to_status IN ('open', 'in_progress', 'blocked', 'completed', 'closed', 'cancelled')", name="ck_office_task_history_to_status"),
        sa.CheckConstraint("from_status IS NULL OR from_status IN ('open', 'in_progress', 'blocked', 'completed', 'closed', 'cancelled')", name="ck_office_task_history_from_status"),
        sa.ForeignKeyConstraint(["task_id"], ["coordination.office_tasks.id"], name="fk_office_task_status_history_task_id", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["actor_id"], ["core.users.id"], name="fk_office_task_status_history_actor_id", ondelete="RESTRICT"),
        schema="coordination",
    )
    op.create_index("ix_office_task_status_history_task_created", "office_task_status_history",
                    ["task_id", "created_at"], schema="coordination")
    op.create_table(
        "office_task_assignment_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("task_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_user_id", postgresql.UUID(as_uuid=True)),
        sa.Column("to_user_id", postgresql.UUID(as_uuid=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["task_id"], ["coordination.office_tasks.id"], name="fk_office_task_assignment_history_task_id", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["actor_id"], ["core.users.id"], name="fk_office_task_assignment_history_actor_id", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["from_user_id"], ["core.users.id"], name="fk_office_task_assignment_history_from_user_id", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["to_user_id"], ["core.users.id"], name="fk_office_task_assignment_history_to_user_id", ondelete="RESTRICT"),
        schema="coordination",
    )
    op.create_index("ix_office_task_assignment_history_task_created", "office_task_assignment_history",
                    ["task_id", "created_at"], schema="coordination")
    op.create_table(
        "office_task_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("task_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("added_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("task_id", "document_id", name="uq_office_task_documents_task_document"),
        sa.ForeignKeyConstraint(["task_id"], ["coordination.office_tasks.id"], name="fk_office_task_documents_task_id", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["document_id"], ["knowledge.documents.id"], name="fk_office_task_documents_document_id", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["added_by_id"], ["core.users.id"], name="fk_office_task_documents_added_by_id", ondelete="RESTRICT"),
        schema="coordination",
    )
    op.create_index("ix_office_task_documents_task", "office_task_documents", ["task_id"], schema="coordination")
    op.execute("""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sk_gov360_app') THEN
                RAISE EXCEPTION 'Required database role sk_gov360_app does not exist';
            END IF;
        END
        $$;
    """)
    op.execute("GRANT USAGE ON SCHEMA coordination TO sk_gov360_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON TABLE coordination.office_tasks TO sk_gov360_app")
    op.execute("GRANT SELECT, INSERT ON TABLE coordination.office_task_status_history TO sk_gov360_app")
    op.execute("GRANT SELECT, INSERT ON TABLE coordination.office_task_assignment_history TO sk_gov360_app")
    op.execute("GRANT SELECT, INSERT, DELETE ON TABLE coordination.office_task_documents TO sk_gov360_app")


def downgrade() -> None:
    op.execute("REVOKE SELECT, INSERT ON TABLE coordination.office_task_status_history FROM sk_gov360_app")
    op.execute("REVOKE SELECT, INSERT ON TABLE coordination.office_task_assignment_history FROM sk_gov360_app")
    op.execute("REVOKE SELECT, INSERT, DELETE ON TABLE coordination.office_task_documents FROM sk_gov360_app")
    op.drop_index("ix_office_task_documents_task", table_name="office_task_documents", schema="coordination")
    op.drop_table("office_task_documents", schema="coordination")
    op.drop_index("ix_office_task_assignment_history_task_created", table_name="office_task_assignment_history", schema="coordination")
    op.drop_table("office_task_assignment_history", schema="coordination")
    op.execute("REVOKE SELECT, INSERT, UPDATE ON TABLE coordination.office_tasks FROM sk_gov360_app")
    op.drop_index("ix_office_task_status_history_task_created", table_name="office_task_status_history", schema="coordination")
    op.drop_table("office_task_status_history", schema="coordination")
    op.drop_index("ix_office_tasks_creator_created", table_name="office_tasks", schema="coordination")
    op.drop_index("ix_office_tasks_assignee_status_due", table_name="office_tasks", schema="coordination")
    op.drop_index("ix_office_tasks_scope_status_due", table_name="office_tasks", schema="coordination")
    op.drop_table("office_tasks", schema="coordination")
