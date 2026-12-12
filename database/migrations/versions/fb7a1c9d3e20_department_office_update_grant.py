"""Grant the application role the office metadata update privilege.

Revision ID: fb7a1c9d3e20
Revises: fa1d8c4e2b70
"""
from alembic import op


revision = "fb7a1c9d3e20"
down_revision = "fa1d8c4e2b70"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "GRANT UPDATE ON TABLE coordination.department_offices TO sk_gov360_app"
    )


def downgrade() -> None:
    op.execute(
        "REVOKE UPDATE ON TABLE coordination.department_offices FROM sk_gov360_app"
    )
