
"""add actor roles to audit logs

Revision ID: b45c7f1d89a0
Revises: ba266e8f3d52
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "b45c7f1d89a0"
down_revision: Union[str, Sequence[str], None] = "ba266e8f3d52"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "audit_logs",
        sa.Column(
            "actor_roles",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        schema="audit",
    )


def downgrade() -> None:
    op.drop_column(
        "audit_logs",
        "actor_roles",
        schema="audit",
    )
