"""Add deterministic append order to the notification consent ledger.

Revision ID: fc9d2e6b4a10
Revises: fb7a1c9d3e20
"""
from alembic import op
import sqlalchemy as sa


revision = "fc9d2e6b4a10"
down_revision = "fb7a1c9d3e20"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_index(
        "ix_notification_consent_latest",
        table_name="notification_consent_records",
        schema="research",
    )
    op.add_column(
        "notification_consent_records",
        sa.Column(
            "recorded_order",
            sa.BigInteger(),
            sa.Identity(always=False),
            nullable=False,
        ),
        schema="research",
    )
    op.create_index(
        "ix_notification_consent_latest",
        "notification_consent_records",
        ["recipient_user_id", "channel", "effective_at", "recorded_order"],
        schema="research",
    )


def downgrade() -> None:
    op.drop_index(
        "ix_notification_consent_latest",
        table_name="notification_consent_records",
        schema="research",
    )
    op.drop_column(
        "notification_consent_records",
        "recorded_order",
        schema="research",
    )
    op.create_index(
        "ix_notification_consent_latest",
        "notification_consent_records",
        ["recipient_user_id", "channel", "effective_at", "created_at"],
        schema="research",
    )
