"""Add encrypted citizen grievance case management.

Revision ID: b7d49c206fe1
Revises: 4ac21f09d7b3
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "b7d49c206fe1"
down_revision = "4ac21f09d7b3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS grievances")
    op.create_table(
        "grievances",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("reference_code", sa.String(40), nullable=False),
        sa.Column("constituency_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("area_id", postgresql.UUID(as_uuid=True)),
        sa.Column("department_id", postgresql.UUID(as_uuid=True)),
        sa.Column("assigned_to_id", postgresql.UUID(as_uuid=True)),
        sa.Column("created_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("category", sa.String(80), nullable=False),
        sa.Column("priority", sa.String(20), nullable=False, server_default=sa.text("'normal'")),
        sa.Column("status", sa.String(32), nullable=False, server_default=sa.text("'submitted'")),
        sa.Column("language", sa.String(5), nullable=False, server_default=sa.text("'mr'")),
        sa.Column("channel", sa.String(20), nullable=False, server_default=sa.text("'office'")),
        sa.Column("contact_encrypted", sa.LargeBinary(), nullable=False),
        sa.Column("content_encrypted", sa.LargeBinary(), nullable=False),
        sa.Column("resolution_encrypted", sa.LargeBinary()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("assigned_at", sa.DateTime(timezone=True)),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "status IN ('submitted', 'triaged', 'in_progress', 'waiting_on_department', 'resolved', 'closed', 'rejected')",
            name="ck_grievances_status",
        ),
        sa.CheckConstraint("priority IN ('low', 'normal', 'high', 'urgent')", name="ck_grievances_priority"),
        sa.CheckConstraint("language IN ('mr', 'hi', 'en')", name="ck_grievances_language"),
        sa.CheckConstraint("channel IN ('office', 'phone', 'email', 'whatsapp', 'web', 'other')", name="ck_grievances_channel"),
        sa.CheckConstraint("category ~ '^[a-z][a-z0-9_]{1,79}$'", name="ck_grievances_category"),
        sa.CheckConstraint("length(trim(reference_code)) > 0", name="ck_grievances_reference_nonempty"),
        sa.CheckConstraint(
            "CASE WHEN octet_length(contact_encrypted) >= 30 THEN get_byte(contact_encrypted, 0) = 1 ELSE false END",
            name="ck_grievances_contact_ciphertext_format",
        ),
        sa.CheckConstraint(
            "CASE WHEN octet_length(content_encrypted) >= 30 THEN get_byte(content_encrypted, 0) = 1 ELSE false END",
            name="ck_grievances_content_ciphertext_format",
        ),
        sa.CheckConstraint(
            "resolution_encrypted IS NULL OR CASE WHEN octet_length(resolution_encrypted) >= 30 THEN get_byte(resolution_encrypted, 0) = 1 ELSE false END",
            name="ck_grievances_resolution_ciphertext_format",
        ),
        sa.ForeignKeyConstraint(
            ["constituency_id"], ["constituency.constituencies.id"],
            name="fk_grievances_constituency_id", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["constituency_id", "area_id"],
            ["constituency.areas.constituency_id", "constituency.areas.id"],
            name="fk_grievances_area_in_constituency",
        ),
        sa.ForeignKeyConstraint(
            ["department_id"], ["coordination.departments.id"],
            name="fk_grievances_department_id", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["assigned_to_id"], ["core.users.id"],
            name="fk_grievances_assigned_to_id", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"], ["core.users.id"],
            name="fk_grievances_created_by_id", ondelete="RESTRICT",
        ),
        schema="grievances",
    )
    op.create_index("uq_grievances_reference_code", "grievances", ["reference_code"], unique=True, schema="grievances")
    op.create_index("ix_grievances_constituency_status_created", "grievances", ["constituency_id", "status", "created_at"], schema="grievances")
    op.create_index("ix_grievances_department_status", "grievances", ["department_id", "status"], schema="grievances")
    op.create_index("ix_grievances_assignee_status", "grievances", ["assigned_to_id", "status"], schema="grievances")
    op.execute("""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sk_gov360_app') THEN
                RAISE EXCEPTION 'Required database role sk_gov360_app does not exist';
            END IF;
        END
        $$;
    """)
    op.execute("GRANT USAGE ON SCHEMA grievances TO sk_gov360_app")
    op.execute("GRANT SELECT, INSERT ON TABLE grievances.grievances TO sk_gov360_app")
    op.execute("""
        GRANT UPDATE (status, priority, department_id, assigned_to_id,
                      assigned_at, resolved_at, resolution_encrypted, updated_at)
        ON TABLE grievances.grievances TO sk_gov360_app
    """)


def downgrade() -> None:
    op.execute("""
        REVOKE UPDATE (status, priority, department_id, assigned_to_id,
                       assigned_at, resolved_at, resolution_encrypted, updated_at)
        ON TABLE grievances.grievances FROM sk_gov360_app
    """)
    op.execute("REVOKE SELECT, INSERT ON TABLE grievances.grievances FROM sk_gov360_app")
    op.execute("REVOKE USAGE ON SCHEMA grievances FROM sk_gov360_app")
    op.drop_index("ix_grievances_assignee_status", table_name="grievances", schema="grievances")
    op.drop_index("ix_grievances_department_status", table_name="grievances", schema="grievances")
    op.drop_index("ix_grievances_constituency_status_created", table_name="grievances", schema="grievances")
    op.drop_index("uq_grievances_reference_code", table_name="grievances", schema="grievances")
    op.drop_table("grievances", schema="grievances")
