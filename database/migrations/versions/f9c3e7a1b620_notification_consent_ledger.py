"""Add append-only, evidence-referenced notification consent ledger.

Revision ID: f9c3e7a1b620
Revises: f8b2d4e6a910
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "f9c3e7a1b620"
down_revision = "f8b2d4e6a910"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "notification_consent_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("recipient_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("channel", sa.String(16), nullable=False),
        sa.Column("consent_status", sa.String(16), nullable=False),
        sa.Column("source", sa.String(80), nullable=False),
        sa.Column("evidence_ref", sa.String(160), nullable=False),
        sa.Column("recorded_by_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("effective_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.CheckConstraint(
            "channel IN ('whatsapp', 'email', 'sms', 'in_app')",
            name="ck_notification_consent_channel",
        ),
        sa.CheckConstraint(
            "consent_status IN ('allowed', 'denied', 'revoked')",
            name="ck_notification_consent_status",
        ),
        sa.CheckConstraint(
            "length(trim(source)) BETWEEN 2 AND 80",
            name="ck_notification_consent_source",
        ),
        sa.CheckConstraint(
            "length(trim(evidence_ref)) BETWEEN 8 AND 160",
            name="ck_notification_consent_evidence_ref",
        ),
        sa.ForeignKeyConstraint(
            ["recipient_user_id"], ["core.users.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["recorded_by_id"], ["core.users.id"], ondelete="RESTRICT"
        ),
        schema="research",
    )
    op.create_index(
        "ix_notification_consent_latest",
        "notification_consent_records",
        ["recipient_user_id", "channel", "effective_at", "created_at"],
        schema="research",
    )
    op.execute(
        "DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles "
        "WHERE rolname = 'sk_gov360_app') THEN "
        "RAISE EXCEPTION 'Required database role sk_gov360_app does not exist'; "
        "END IF; END $$;"
    )
    op.execute("GRANT USAGE ON SCHEMA research TO sk_gov360_app")
    # Ledger writes are append-only: application role cannot update/delete evidence.
    op.execute(
        "GRANT SELECT, INSERT ON TABLE research.notification_consent_records "
        "TO sk_gov360_app"
    )


def downgrade() -> None:
    op.execute(
        "REVOKE SELECT, INSERT ON TABLE research.notification_consent_records "
        "FROM sk_gov360_app"
    )
    op.drop_index(
        "ix_notification_consent_latest",
        table_name="notification_consent_records",
        schema="research",
    )
    op.drop_table("notification_consent_records", schema="research")
