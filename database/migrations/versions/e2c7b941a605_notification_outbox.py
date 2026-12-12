"""Add consent-gated notification outbox metadata; delivery remains disabled.

Revision ID: e2c7b941a605
Revises: c4a81d2e7f90
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "e2c7b941a605"
down_revision = "c4a81d2e7f90"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.create_table("notification_outbox",
        sa.Column("id",postgresql.UUID(as_uuid=True),primary_key=True,server_default=sa.text("gen_random_uuid()")),
        sa.Column("idempotency_key",sa.String(160),nullable=False),
        sa.Column("recipient_user_id",postgresql.UUID(as_uuid=True),nullable=False),
        sa.Column("channel",sa.String(16),nullable=False),
        sa.Column("template_key",sa.String(120),nullable=False),
        sa.Column("locale",sa.String(2),nullable=False),
        sa.Column("related_resource_type",sa.String(80),nullable=False),
        sa.Column("related_resource_id",postgresql.UUID(as_uuid=True),nullable=False),
        sa.Column("requested_by_id",postgresql.UUID(as_uuid=True)),
        sa.Column("correlation_id",sa.String(100),nullable=False),
        sa.Column("status",sa.String(16),nullable=False,server_default="queued"),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        sa.UniqueConstraint("idempotency_key",name="uq_notification_outbox_idempotency"),
        sa.CheckConstraint("channel IN ('in_app','whatsapp','email','sms')",name="ck_notification_outbox_channel"),
        sa.CheckConstraint("locale IN ('mr','hi','en')",name="ck_notification_outbox_locale"),
        sa.CheckConstraint("status = 'queued'",name="ck_notification_outbox_delivery_disabled"),
        sa.CheckConstraint("length(trim(template_key)) > 0 AND length(trim(related_resource_type)) > 0",name="ck_notification_outbox_reference"),
        sa.ForeignKeyConstraint(["recipient_user_id"],["core.users.id"],ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["requested_by_id"],["core.users.id"],ondelete="RESTRICT"),
        schema="research")
    op.create_index("ix_notification_outbox_recipient_created","notification_outbox",["recipient_user_id","created_at"],schema="research")
    op.execute("DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sk_gov360_app') THEN RAISE EXCEPTION 'Required database role sk_gov360_app does not exist'; END IF; END $$;")
    op.execute("GRANT USAGE ON SCHEMA research TO sk_gov360_app")
    op.execute("GRANT SELECT, INSERT ON TABLE research.notification_outbox TO sk_gov360_app")

def downgrade() -> None:
    op.execute("REVOKE SELECT, INSERT ON TABLE research.notification_outbox FROM sk_gov360_app")
    op.drop_index("ix_notification_outbox_recipient_created",table_name="notification_outbox",schema="research")
    op.drop_table("notification_outbox",schema="research")
