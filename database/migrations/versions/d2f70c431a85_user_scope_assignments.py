"""Add explicit, revocable user geographic and organizational scope grants.

Revision ID: d2f70c431a85
Revises: b7d49c206fe1
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "d2f70c431a85"
down_revision = "b7d49c206fe1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_scope_assignments",
        sa.Column(
            "id", postgresql.UUID(as_uuid=True), primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("geography_level", sa.String(20)),
        sa.Column("constituency_id", postgresql.UUID(as_uuid=True)),
        sa.Column("geography_name", sa.String(150)),
        sa.Column("organization_level", sa.String(20)),
        sa.Column("department_id", postgresql.UUID(as_uuid=True)),
        sa.Column("office_id", postgresql.UUID(as_uuid=True)),
        sa.Column("scope_key", sa.String(500), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("granted_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("updated_by_id", postgresql.UUID(as_uuid=True)),
        sa.Column("revoked_by_id", postgresql.UUID(as_uuid=True)),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "(geography_level IS NULL AND constituency_id IS NULL AND geography_name IS NULL) "
            "OR (geography_level = 'constituency' AND constituency_id IS NOT NULL AND geography_name IS NULL) "
            "OR (geography_level IN ('district', 'state') AND constituency_id IS NULL AND geography_name IS NOT NULL)",
            name="ck_user_scope_assignments_geography_shape",
        ),
        sa.CheckConstraint(
            "(organization_level IS NULL AND department_id IS NULL AND office_id IS NULL) "
            "OR (organization_level = 'department' AND department_id IS NOT NULL AND office_id IS NULL) "
            "OR (organization_level = 'office' AND department_id IS NULL AND office_id IS NOT NULL)",
            name="ck_user_scope_assignments_organization_shape",
        ),
        sa.CheckConstraint(
            "geography_level IS NOT NULL OR organization_level IS NOT NULL",
            name="ck_user_scope_assignments_nonempty_scope",
        ),
        sa.CheckConstraint("length(trim(scope_key)) > 0", name="ck_user_scope_assignments_key_nonempty"),
        sa.CheckConstraint("length(trim(reason)) > 0", name="ck_user_scope_assignments_reason_nonempty"),
        sa.CheckConstraint(
            "(revoked_at IS NULL AND revoked_by_id IS NULL) OR "
            "(revoked_at IS NOT NULL AND revoked_by_id IS NOT NULL)",
            name="ck_user_scope_assignments_revocation_pair",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["core.users.id"], name="fk_user_scope_assignments_user", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["granted_by_id"], ["core.users.id"], name="fk_user_scope_assignments_granted_by", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["updated_by_id"], ["core.users.id"], name="fk_user_scope_assignments_updated_by", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["revoked_by_id"], ["core.users.id"], name="fk_user_scope_assignments_revoked_by", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["constituency_id"], ["constituency.constituencies.id"],
            name="fk_user_scope_assignments_constituency", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["department_id"], ["coordination.departments.id"],
            name="fk_user_scope_assignments_department", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["office_id"], ["coordination.department_offices.id"],
            name="fk_user_scope_assignments_office", ondelete="RESTRICT",
        ),
        schema="core",
    )
    op.create_index(
        "ix_user_scope_assignments_user",
        "user_scope_assignments",
        ["user_id"],
        schema="core",
    )
    op.create_index(
        "uq_user_scope_assignments_active_key",
        "user_scope_assignments",
        ["user_id", "scope_key"],
        unique=True,
        schema="core",
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.execute("""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sk_gov360_app') THEN
                RAISE EXCEPTION 'Required database role sk_gov360_app does not exist';
            END IF;
        END
        $$;
    """)
    op.execute("GRANT SELECT, INSERT ON TABLE core.user_scope_assignments TO sk_gov360_app")
    op.execute(
        "GRANT UPDATE (expires_at, updated_by_id, updated_at, revoked_at, revoked_by_id) "
        "ON TABLE core.user_scope_assignments TO sk_gov360_app"
    )


def downgrade() -> None:
    op.execute(
        "REVOKE UPDATE (expires_at, updated_by_id, updated_at, revoked_at, revoked_by_id) "
        "ON TABLE core.user_scope_assignments FROM sk_gov360_app"
    )
    op.execute("REVOKE SELECT, INSERT ON TABLE core.user_scope_assignments FROM sk_gov360_app")
    op.drop_index(
        "uq_user_scope_assignments_active_key",
        table_name="user_scope_assignments",
        schema="core",
    )
    op.drop_index(
        "ix_user_scope_assignments_user",
        table_name="user_scope_assignments",
        schema="core",
    )
    op.drop_table("user_scope_assignments", schema="core")
