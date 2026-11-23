
"""restrict audit user deletion

Revision ID: c3638ed822ff
Revises: 7fb7218969f4
Create Date: 2026-11-23
"""

from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "c3638ed822ff"
down_revision: Union[str, Sequence[str], None] = "7fb7218969f4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Prevent deletion of users referenced by audit logs."""

    op.drop_constraint(
        "audit_logs_user_id_fkey",
        "audit_logs",
        schema="audit",
        type_="foreignkey",
    )

    op.create_foreign_key(
        "audit_logs_user_id_fkey",
        "audit_logs",
        "users",
        ["user_id"],
        ["id"],
        source_schema="audit",
        referent_schema="core",
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    """Restore the previous SET NULL behavior."""

    op.drop_constraint(
        "audit_logs_user_id_fkey",
        "audit_logs",
        schema="audit",
        type_="foreignkey",
    )

    op.create_foreign_key(
        "audit_logs_user_id_fkey",
        "audit_logs",
        "users",
        ["user_id"],
        ["id"],
        source_schema="audit",
        referent_schema="core",
        ondelete="SET NULL",
    )
