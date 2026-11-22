
"""add token revocations

Revision ID: 520682059bc0
Revises: 38a8b3cf8310
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "520682059bc0"
down_revision: Union[str, Sequence[str], None] = "38a8b3cf8310"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "token_revocations",
        sa.Column(
            "id",
            sa.BigInteger(),
            primary_key=True,
            autoincrement=True,
        ),
        sa.Column(
            "jti",
            sa.String(length=36),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("core.users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "expires_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column(
            "revoked_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "reason",
            sa.String(length=50),
            nullable=False,
            server_default="LOGOUT",
        ),
        sa.UniqueConstraint(
            "jti",
            name="uq_token_revocations_jti",
        ),
        schema="core",
    )

    op.create_index(
        "ix_token_revocations_user_id",
        "token_revocations",
        ["user_id"],
        schema="core",
    )

    op.create_index(
        "ix_token_revocations_expires_at",
        "token_revocations",
        ["expires_at"],
        schema="core",
    )


def downgrade() -> None:
    op.drop_index(
        "ix_token_revocations_expires_at",
        table_name="token_revocations",
        schema="core",
    )

    op.drop_index(
        "ix_token_revocations_user_id",
        table_name="token_revocations",
        schema="core",
    )

    op.drop_table(
        "token_revocations",
        schema="core",
    )
