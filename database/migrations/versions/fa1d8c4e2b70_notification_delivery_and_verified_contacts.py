"""Enable fenced notification delivery and encrypted verified WhatsApp contacts.

Revision ID: fa1d8c4e2b70
Revises: f9c3e7a1b620
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "fa1d8c4e2b70"
down_revision = "f9c3e7a1b620"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_notification_outbox_delivery_disabled", "notification_outbox", schema="research", type_="check")
    op.add_column("notification_outbox", sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"), schema="research")
    op.add_column("notification_outbox", sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"), schema="research")
    op.add_column("notification_outbox", sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()), schema="research")
    op.add_column("notification_outbox", sa.Column("worker_id", sa.String(100)), schema="research")
    op.add_column("notification_outbox", sa.Column("lease_generation", sa.Integer(), nullable=False, server_default="0"), schema="research")
    op.add_column("notification_outbox", sa.Column("lease_expires_at", sa.DateTime(timezone=True)), schema="research")
    op.add_column("notification_outbox", sa.Column("provider_message_id", sa.String(200)), schema="research")
    op.add_column("notification_outbox", sa.Column("delivered_at", sa.DateTime(timezone=True)), schema="research")
    op.add_column("notification_outbox", sa.Column("error_code", sa.String(80)), schema="research")
    op.alter_column("notification_outbox", "status", type_=sa.String(20), schema="research")
    op.create_check_constraint("ck_notification_outbox_status", "notification_outbox",
        "status IN ('queued','processing','delivered','failed','cancelled','outcome_unknown')", schema="research")
    op.create_check_constraint("ck_notification_outbox_attempts", "notification_outbox",
        "attempts >= 0 AND max_attempts BETWEEN 1 AND 10 AND lease_generation >= 0", schema="research")
    op.create_index("ix_notification_outbox_claim", "notification_outbox",
        ["channel", "status", "next_attempt_at", "created_at"], schema="research")
    op.create_table(
        "whatsapp_verified_contacts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("recipient_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("encrypted_e164", sa.LargeBinary(), nullable=False),
        sa.Column("number_fingerprint", sa.String(64), nullable=False),
        sa.Column("verification_status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("verified_at", sa.DateTime(timezone=True)),
        sa.Column("verified_by_id", postgresql.UUID(as_uuid=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["recipient_user_id"], ["core.users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["verified_by_id"], ["core.users.id"], ondelete="RESTRICT"),
        sa.CheckConstraint("length(number_fingerprint) = 64", name="ck_whatsapp_contact_fingerprint"),
        sa.CheckConstraint("verification_status IN ('pending','verified','revoked')", name="ck_whatsapp_contact_status"),
        schema="research",
    )
    op.create_index("uq_whatsapp_contact_fingerprint", "whatsapp_verified_contacts", ["number_fingerprint"], unique=True, schema="research")
    op.create_index("ix_whatsapp_contact_user_status", "whatsapp_verified_contacts", ["recipient_user_id", "verification_status"], schema="research")
    op.create_table(
        "whatsapp_verification_challenges",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("recipient_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("encrypted_e164", sa.LargeBinary(), nullable=False),
        sa.Column("number_fingerprint", sa.String(64), nullable=False),
        sa.Column("code_hash", sa.String(128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["recipient_user_id"], ["core.users.id"], ondelete="RESTRICT"),
        sa.CheckConstraint("attempts BETWEEN 0 AND 5", name="ck_whatsapp_challenge_attempts"),
        sa.CheckConstraint("status IN ('pending','verified','expired','locked','cancelled')", name="ck_whatsapp_challenge_status"),
        schema="research",
    )
    op.create_index("ix_whatsapp_challenge_user_status", "whatsapp_verification_challenges",
        ["recipient_user_id", "status", "expires_at"], schema="research")
    op.execute("GRANT SELECT, UPDATE ON TABLE research.notification_outbox TO sk_gov360_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON TABLE research.whatsapp_verified_contacts TO sk_gov360_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON TABLE research.whatsapp_verification_challenges TO sk_gov360_app")


def downgrade() -> None:
    op.execute("REVOKE SELECT, UPDATE ON TABLE research.notification_outbox FROM sk_gov360_app")
    op.execute("REVOKE SELECT, INSERT, UPDATE ON TABLE research.whatsapp_verified_contacts FROM sk_gov360_app")
    op.execute("REVOKE SELECT, INSERT, UPDATE ON TABLE research.whatsapp_verification_challenges FROM sk_gov360_app")
    op.drop_index("ix_whatsapp_challenge_user_status", table_name="whatsapp_verification_challenges", schema="research")
    op.drop_table("whatsapp_verification_challenges", schema="research")
    op.drop_index("ix_whatsapp_contact_user_status", table_name="whatsapp_verified_contacts", schema="research")
    op.drop_index("uq_whatsapp_contact_fingerprint", table_name="whatsapp_verified_contacts", schema="research")
    op.drop_table("whatsapp_verified_contacts", schema="research")
    op.drop_index("ix_notification_outbox_claim", table_name="notification_outbox", schema="research")
    op.drop_constraint("ck_notification_outbox_attempts", "notification_outbox", schema="research", type_="check")
    op.drop_constraint("ck_notification_outbox_status", "notification_outbox", schema="research", type_="check")
    op.alter_column("notification_outbox", "status", type_=sa.String(16), schema="research")
    op.create_check_constraint("ck_notification_outbox_delivery_disabled", "notification_outbox", "status = 'queued'", schema="research")
    for column in ("error_code","delivered_at","provider_message_id","lease_expires_at","lease_generation","worker_id","next_attempt_at","max_attempts","attempts"):
        op.drop_column("notification_outbox", column, schema="research")
