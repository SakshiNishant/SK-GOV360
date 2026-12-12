"""Add multilingual government department directory.

Revision ID: 4ac21f09d7b3
Revises: f2a9c6d8b410
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "4ac21f09d7b3"
down_revision = "f2a9c6d8b410"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS coordination")
    op.create_table(
        "departments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.String(60), nullable=False),
        sa.Column("name_en", sa.String(200), nullable=False),
        sa.Column("name_mr", sa.String(200)),
        sa.Column("name_hi", sa.String(200)),
        sa.Column("department_type", sa.String(40), nullable=False,
                  server_default=sa.text("'government'")),
        sa.Column("parent_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("description", sa.Text()),
        sa.Column("is_active", sa.Boolean(), nullable=False,
                  server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.CheckConstraint("length(trim(code)) > 0", name="ck_departments_code_nonempty"),
        sa.CheckConstraint("length(trim(name_en)) > 0", name="ck_departments_name_en_nonempty"),
        sa.UniqueConstraint("code", name="uq_departments_code"),
        sa.ForeignKeyConstraint(
            ["parent_id"], ["coordination.departments.id"],
            name="fk_departments_parent_id", ondelete="RESTRICT",
        ),
        schema="coordination",
    )
    op.create_index(
        "uq_departments_code_ci", "departments", [sa.text("upper(code)")],
        unique=True, schema="coordination",
    )
    op.create_table(
        "department_offices",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("constituency_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("area_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("name_en", sa.String(200), nullable=False),
        sa.Column("name_mr", sa.String(200)),
        sa.Column("name_hi", sa.String(200)),
        sa.Column("address", sa.Text()),
        sa.Column("public_phone", sa.String(30)),
        sa.Column("public_email", sa.String(255)),
        sa.Column("is_active", sa.Boolean(), nullable=False,
                  server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.CheckConstraint("length(trim(name_en)) > 0", name="ck_department_offices_name_nonempty"),
        sa.ForeignKeyConstraint(
            ["department_id"], ["coordination.departments.id"],
            name="fk_department_offices_department_id", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["constituency_id"], ["constituency.constituencies.id"],
            name="fk_department_offices_constituency_id", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["constituency_id", "area_id"],
            ["constituency.areas.constituency_id", "constituency.areas.id"],
            name="fk_department_offices_area_in_constituency",
        ),
        schema="coordination",
    )
    op.create_index(
        "ix_department_offices_constituency_id", "department_offices",
        ["constituency_id"], schema="coordination",
    )
    op.create_index(
        "ix_department_offices_department_id", "department_offices",
        ["department_id"], schema="coordination",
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
    op.execute("GRANT USAGE ON SCHEMA coordination TO sk_gov360_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON TABLE coordination.departments TO sk_gov360_app")
    op.execute("GRANT SELECT, INSERT ON TABLE coordination.department_offices TO sk_gov360_app")


def downgrade() -> None:
    op.execute("REVOKE SELECT, INSERT ON TABLE coordination.department_offices FROM sk_gov360_app")
    op.execute("REVOKE SELECT, INSERT, UPDATE ON TABLE coordination.departments FROM sk_gov360_app")
    op.execute("REVOKE USAGE ON SCHEMA coordination FROM sk_gov360_app")
    op.drop_index("ix_department_offices_department_id", table_name="department_offices", schema="coordination")
    op.drop_index("ix_department_offices_constituency_id", table_name="department_offices", schema="coordination")
    op.drop_table("department_offices", schema="coordination")
    op.drop_index("uq_departments_code_ci", table_name="departments", schema="coordination")
    op.drop_table("departments", schema="coordination")
