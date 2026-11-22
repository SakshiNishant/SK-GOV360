
"""add PostgreSQL login rate limits

Revision ID: 7fb7218969f4
Revises: 520682059bc0
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "7fb7218969f4"
down_revision: Union[str, Sequence[str], None] = "520682059bc0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "login_rate_limits",
        sa.Column(
            "bucket_key",
            sa.String(length=64),
            primary_key=True,
            nullable=False,
        ),
        sa.Column(
            "scope",
            sa.String(length=20),
            nullable=False,
        ),
        sa.Column(
            "attempt_count",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "window_started_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "blocked_until",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "scope IN ('IP', 'IP_IDENTITY')",
            name="ck_login_rate_limits_scope",
        ),
        sa.CheckConstraint(
            "attempt_count >= 0",
            name="ck_login_rate_limits_attempt_count",
        ),
        schema="core",
    )

    op.create_index(
        "ix_login_rate_limits_updated_at",
        "login_rate_limits",
        ["updated_at"],
        schema="core",
    )


def downgrade() -> None:
    op.drop_index(
        "ix_login_rate_limits_updated_at",
        table_name="login_rate_limits",
        schema="core",
    )

    op.drop_table(
        "login_rate_limits",
        schema="core",
    )
