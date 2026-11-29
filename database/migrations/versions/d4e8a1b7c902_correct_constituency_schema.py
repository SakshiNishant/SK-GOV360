"""Correct constituency schema to match SQLAlchemy models.

Revision ID: d4e8a1b7c902
Revises: c81d2e6a4b90
"""
from alembic import op
import sqlalchemy as sa


revision = "d4e8a1b7c902"
down_revision = "c81d2e6a4b90"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "constituencies", "updated_by",
        schema="constituency",
        existing_type=sa.UUID(),
        existing_nullable=False,
        nullable=True,
    )
    op.alter_column(
        "constituencies", "name",
        schema="constituency",
        existing_type=sa.String(255),
        type_=sa.String(200),
        existing_nullable=False,
    )
    op.alter_column(
        "constituencies", "code",
        schema="constituency",
        existing_type=sa.String(100),
        type_=sa.String(50),
        existing_nullable=False,
    )
    op.alter_column(
        "constituencies", "state",
        schema="constituency",
        existing_type=sa.String(100),
        type_=sa.String(150),
        existing_nullable=False,
    )

    op.alter_column(
        "areas", "name",
        schema="constituency",
        existing_type=sa.String(255),
        type_=sa.String(200),
        existing_nullable=False,
    )
    op.alter_column(
        "areas", "code",
        schema="constituency",
        existing_type=sa.String(100),
        type_=sa.String(50),
        existing_nullable=False,
    )
    op.alter_column(
        "areas", "area_type",
        schema="constituency",
        existing_type=sa.String(40),
        type_=sa.String(30),
        existing_nullable=False,
    )


def downgrade() -> None:
    bind = op.get_bind()

    # Refuse narrowing if data would be truncated or rejected.
    checks = [
        (
            "constituencies",
            "name",
            255,
            200,
        ),
        (
            "constituencies",
            "code",
            100,
            50,
        ),
        (
            "constituencies",
            "state",
            100,
            150,
        ),
        (
            "areas",
            "name",
            255,
            200,
        ),
        (
            "areas",
            "code",
            100,
            50,
        ),
        (
            "areas",
            "area_type",
            40,
            30,
        ),
    ]

    for table, column, old_limit, current_limit in checks:
        # Downgrade restores old_limit. Check only when that limit
        # is smaller than the current column limit.
        if old_limit >= current_limit:
            continue

        has_long_value = bind.execute(
            sa.text(
                f'SELECT EXISTS ('
                f'SELECT 1 FROM constituency."{table}" '
                f'WHERE length("{column}") > :limit)'
            ),
            {"limit": old_limit},
        ).scalar_one()

        if has_long_value:
            raise RuntimeError(
                f"Downgrade blocked: {table}.{column} contains "
                f"values longer than the previous limit ({old_limit})."
            )

    # Restore the old NOT NULL requirement without losing actor attribution.
    op.execute(
        sa.text(
            "UPDATE constituency.constituencies "
            "SET updated_by = created_by "
            "WHERE updated_by IS NULL"
        )
    )

    op.alter_column(
        "areas", "area_type",
        schema="constituency",
        existing_type=sa.String(30),
        type_=sa.String(40),
        existing_nullable=False,
    )
    op.alter_column(
        "areas", "code",
        schema="constituency",
        existing_type=sa.String(50),
        type_=sa.String(100),
        existing_nullable=False,
    )
    op.alter_column(
        "areas", "name",
        schema="constituency",
        existing_type=sa.String(200),
        type_=sa.String(255),
        existing_nullable=False,
    )

    op.alter_column(
        "constituencies", "state",
        schema="constituency",
        existing_type=sa.String(150),
        type_=sa.String(100),
        existing_nullable=False,
    )
    op.alter_column(
        "constituencies", "code",
        schema="constituency",
        existing_type=sa.String(50),
        type_=sa.String(100),
        existing_nullable=False,
    )
    op.alter_column(
        "constituencies", "name",
        schema="constituency",
        existing_type=sa.String(200),
        type_=sa.String(255),
        existing_nullable=False,
    )
    op.alter_column(
        "constituencies", "updated_by",
        schema="constituency",
        existing_type=sa.UUID(),
        existing_nullable=True,
        nullable=False,
    )
