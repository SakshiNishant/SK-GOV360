"""Add scoped development works, milestone, history, task and document links.

Revision ID: d89a3f174c22
Revises: f6b24a8d913e
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "d89a3f174c22"
down_revision = "f6b24a8d913e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS development")
    op.create_table(
        "development_works",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("title", sa.String(250), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("category", sa.String(80), nullable=False),
        sa.Column("location_description", sa.String(500)),
        sa.Column("constituency_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("area_id", postgresql.UUID(as_uuid=True)),
        sa.Column("department_id", postgresql.UUID(as_uuid=True)),
        sa.Column("office_id", postgresql.UUID(as_uuid=True)),
        sa.Column("created_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("financial_year", sa.String(9)),
        sa.Column("estimated_cost", sa.Numeric(16, 2)),
        sa.Column("approved_budget", sa.Numeric(16, 2)),
        sa.Column("funding_source", sa.String(200)),
        sa.Column("start_date", sa.Date()),
        sa.Column("expected_completion_date", sa.Date()),
        sa.Column("actual_completion_date", sa.Date()),
        sa.Column("status", sa.String(20), nullable=False, server_default=sa.text("'planned'")),
        sa.Column("progress_percent", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("length(trim(title)) > 0", name="ck_development_works_title_nonempty"),
        sa.CheckConstraint("length(trim(category)) > 0", name="ck_development_works_category_nonempty"),
        sa.CheckConstraint("progress_percent BETWEEN 0 AND 100", name="ck_development_works_progress_range"),
        sa.CheckConstraint("status IN ('planned', 'in_progress', 'on_hold', 'completed', 'closed', 'cancelled')", name="ck_development_works_status"),
        sa.CheckConstraint("estimated_cost IS NULL OR estimated_cost >= 0", name="ck_development_works_estimated_cost_nonnegative"),
        sa.CheckConstraint("approved_budget IS NULL OR approved_budget >= 0", name="ck_development_works_approved_budget_nonnegative"),
        sa.CheckConstraint("office_id IS NULL OR department_id IS NOT NULL", name="ck_development_works_office_requires_department"),
        sa.CheckConstraint("actual_completion_date IS NULL OR start_date IS NULL OR actual_completion_date >= start_date", name="ck_development_works_completion_after_start"),
        sa.CheckConstraint("expected_completion_date IS NULL OR start_date IS NULL OR expected_completion_date >= start_date", name="ck_development_works_expected_after_start"),
        sa.CheckConstraint("status NOT IN ('completed', 'closed') OR (progress_percent = 100 AND actual_completion_date IS NOT NULL)", name="ck_development_works_completion_requirements"),
        sa.CheckConstraint("financial_year IS NULL OR financial_year ~ '^[0-9]{4}-[0-9]{2}$'", name="ck_development_works_financial_year_format"),
        sa.ForeignKeyConstraint(["constituency_id"], ["constituency.constituencies.id"], name="fk_development_works_constituency_id", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["constituency_id", "area_id"], ["constituency.areas.constituency_id", "constituency.areas.id"], name="fk_development_works_area_in_constituency"),
        sa.ForeignKeyConstraint(["department_id"], ["coordination.departments.id"], name="fk_development_works_department_id", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["office_id"], ["coordination.department_offices.id"], name="fk_development_works_office_id", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["core.users.id"], name="fk_development_works_created_by_id", ondelete="RESTRICT"),
        schema="development",
    )
    op.create_index("ix_development_works_scope_status_due", "development_works", ["constituency_id", "department_id", "office_id", "status", "expected_completion_date"], schema="development")
    op.create_index("ix_development_works_category_status", "development_works", ["category", "status"], schema="development")
    op.create_index("ix_development_works_creator_created", "development_works", ["created_by_id", "created_at"], schema="development")

    op.create_table(
        "development_work_status_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("work_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_status", sa.String(20)),
        sa.Column("to_status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("to_status IN ('planned', 'in_progress', 'on_hold', 'completed', 'closed', 'cancelled')", name="ck_development_work_history_to_status"),
        sa.CheckConstraint("from_status IS NULL OR from_status IN ('planned', 'in_progress', 'on_hold', 'completed', 'closed', 'cancelled')", name="ck_development_work_history_from_status"),
        sa.ForeignKeyConstraint(["work_id"], ["development.development_works.id"], name="fk_development_work_status_history_work_id", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["actor_id"], ["core.users.id"], name="fk_development_work_status_history_actor_id", ondelete="RESTRICT"),
        schema="development",
    )
    op.create_index("ix_development_work_status_history_work_created", "development_work_status_history", ["work_id", "created_at"], schema="development")

    op.create_table(
        "development_work_progress_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("work_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_progress", sa.Integer(), nullable=False),
        sa.Column("to_progress", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("from_progress BETWEEN 0 AND 100", name="ck_development_work_progress_history_from_range"),
        sa.CheckConstraint("to_progress BETWEEN 0 AND 100", name="ck_development_work_progress_history_to_range"),
        sa.ForeignKeyConstraint(["work_id"], ["development.development_works.id"], name="fk_development_work_progress_history_work_id", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["actor_id"], ["core.users.id"], name="fk_development_work_progress_history_actor_id", ondelete="RESTRICT"),
        schema="development",
    )
    op.create_index("ix_development_work_progress_history_work_created", "development_work_progress_history", ["work_id", "created_at"], schema="development")

    op.create_table(
        "development_work_milestones",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("work_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("due_date", sa.Date()),
        sa.Column("status", sa.String(20), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("created_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("length(trim(title)) > 0", name="ck_development_work_milestones_title_nonempty"),
        sa.CheckConstraint("status IN ('pending', 'in_progress', 'completed', 'skipped')", name="ck_development_work_milestones_status"),
        sa.CheckConstraint("completed_at IS NULL OR status = 'completed'", name="ck_development_work_milestones_completed_at"),
        sa.ForeignKeyConstraint(["work_id"], ["development.development_works.id"], name="fk_development_work_milestones_work_id", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["core.users.id"], name="fk_development_work_milestones_created_by_id", ondelete="RESTRICT"),
        schema="development",
    )
    op.create_index("ix_development_work_milestones_work_due", "development_work_milestones", ["work_id", "due_date"], schema="development")

    op.create_table(
        "development_work_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("work_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("added_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("work_id", "document_id", name="uq_development_work_documents_work_document"),
        sa.ForeignKeyConstraint(["work_id"], ["development.development_works.id"], name="fk_development_work_documents_work_id", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["document_id"], ["knowledge.documents.id"], name="fk_development_work_documents_document_id", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["added_by_id"], ["core.users.id"], name="fk_development_work_documents_added_by_id", ondelete="RESTRICT"),
        schema="development",
    )
    op.create_index("ix_development_work_documents_work", "development_work_documents", ["work_id"], schema="development")

    op.create_table(
        "development_work_tasks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("work_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("task_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("linked_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("work_id", "task_id", name="uq_development_work_tasks_work_task"),
        sa.ForeignKeyConstraint(["work_id"], ["development.development_works.id"], name="fk_development_work_tasks_work_id", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["task_id"], ["coordination.office_tasks.id"], name="fk_development_work_tasks_task_id", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["linked_by_id"], ["core.users.id"], name="fk_development_work_tasks_linked_by_id", ondelete="RESTRICT"),
        schema="development",
    )
    op.create_index("ix_development_work_tasks_work", "development_work_tasks", ["work_id"], schema="development")

    op.execute("""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sk_gov360_app') THEN
                RAISE EXCEPTION 'Required database role sk_gov360_app does not exist';
            END IF;
        END
        $$;
    """)
    op.execute("GRANT USAGE ON SCHEMA development TO sk_gov360_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON TABLE development.development_works TO sk_gov360_app")
    op.execute("GRANT SELECT, INSERT ON TABLE development.development_work_status_history TO sk_gov360_app")
    op.execute("GRANT SELECT, INSERT ON TABLE development.development_work_progress_history TO sk_gov360_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON TABLE development.development_work_milestones TO sk_gov360_app")
    op.execute("GRANT SELECT, INSERT, DELETE ON TABLE development.development_work_documents TO sk_gov360_app")
    op.execute("GRANT SELECT, INSERT, DELETE ON TABLE development.development_work_tasks TO sk_gov360_app")


def downgrade() -> None:
    op.execute("REVOKE SELECT, INSERT, DELETE ON TABLE development.development_work_tasks FROM sk_gov360_app")
    op.execute("REVOKE SELECT, INSERT, DELETE ON TABLE development.development_work_documents FROM sk_gov360_app")
    op.execute("REVOKE SELECT, INSERT, UPDATE ON TABLE development.development_work_milestones FROM sk_gov360_app")
    op.execute("REVOKE SELECT, INSERT ON TABLE development.development_work_progress_history FROM sk_gov360_app")
    op.execute("REVOKE SELECT, INSERT ON TABLE development.development_work_status_history FROM sk_gov360_app")
    op.execute("REVOKE SELECT, INSERT, UPDATE ON TABLE development.development_works FROM sk_gov360_app")
    op.drop_index("ix_development_work_tasks_work", table_name="development_work_tasks", schema="development")
    op.drop_table("development_work_tasks", schema="development")
    op.drop_index("ix_development_work_documents_work", table_name="development_work_documents", schema="development")
    op.drop_table("development_work_documents", schema="development")
    op.drop_index("ix_development_work_milestones_work_due", table_name="development_work_milestones", schema="development")
    op.drop_table("development_work_milestones", schema="development")
    op.drop_index("ix_development_work_progress_history_work_created", table_name="development_work_progress_history", schema="development")
    op.drop_table("development_work_progress_history", schema="development")
    op.drop_index("ix_development_work_status_history_work_created", table_name="development_work_status_history", schema="development")
    op.drop_table("development_work_status_history", schema="development")
    op.drop_index("ix_development_works_creator_created", table_name="development_works", schema="development")
    op.drop_index("ix_development_works_category_status", table_name="development_works", schema="development")
    op.drop_index("ix_development_works_scope_status_due", table_name="development_works", schema="development")
    op.drop_table("development_works", schema="development")
