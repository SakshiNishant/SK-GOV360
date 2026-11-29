"""Create constituency and administrative areas."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "c81d2e6a4b90"
down_revision = "a7f4c92d1e60"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE SCHEMA IF NOT EXISTS constituency")

    op.create_table(
        "constituencies",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("code", sa.String(length=100), nullable=False),
        sa.Column("district", sa.String(length=150), nullable=False),
        sa.Column("state", sa.String(length=100), server_default="Maharashtra", nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_constituency_name_nonempty"),
        sa.CheckConstraint("length(trim(code)) > 0", name="ck_constituency_code_nonempty"),
        sa.ForeignKeyConstraint(["created_by"], ["core.users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by"], ["core.users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_constituency_code"),
        schema="constituency",
    )

    op.create_table(
        "areas",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("constituency_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("code", sa.String(length=100), nullable=False),
        sa.Column("area_type", sa.String(length=40), nullable=False),
        sa.Column("parent_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "area_type IN ('village', 'gram_panchayat', 'municipal_council', 'ward', 'other')",
            name="ck_constituency_area_type",
        ),
        sa.ForeignKeyConstraint(["constituency_id"], ["constituency.constituencies.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["parent_id"], ["constituency.areas.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by"], ["core.users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("constituency_id", "code", name="uq_constituency_area_code"),
        schema="constituency",
    )

    op.create_index(
        "ix_constituency_areas_constituency_id",
        "areas",
        ["constituency_id"],
        schema="constituency",
    )


def downgrade():
    op.drop_index(
        "ix_constituency_areas_constituency_id",
        table_name="areas",
        schema="constituency",
    )
    op.drop_table("areas", schema="constituency")
    op.drop_table("constituencies", schema="constituency")
    op.execute("DROP SCHEMA constituency")