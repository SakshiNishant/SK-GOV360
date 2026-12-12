"""Append-only, evidence-referenced notification consent ledger."""
from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Identity, Index, String, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class NotificationConsentRecord(Base):
    __tablename__ = "notification_consent_records"
    __table_args__ = (
        CheckConstraint(
            "channel IN ('whatsapp', 'email', 'sms', 'in_app')",
            name="ck_notification_consent_channel",
        ),
        CheckConstraint(
            "consent_status IN ('allowed', 'denied', 'revoked')",
            name="ck_notification_consent_status",
        ),
        CheckConstraint(
            "length(trim(source)) BETWEEN 2 AND 80",
            name="ck_notification_consent_source",
        ),
        CheckConstraint(
            "length(trim(evidence_ref)) BETWEEN 8 AND 160",
            name="ck_notification_consent_evidence_ref",
        ),
        Index(
            "ix_notification_consent_latest",
            "recipient_user_id",
            "channel",
            "effective_at",
            "recorded_order",
        ),
        {"schema": "research"},
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    recipient_user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("core.users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    consent_status: Mapped[str] = mapped_column(String(16), nullable=False)
    source: Mapped[str] = mapped_column(String(80), nullable=False)
    evidence_ref: Mapped[str] = mapped_column(String(160), nullable=False)
    recorded_by_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT")
    )
    effective_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    recorded_order: Mapped[int] = mapped_column(BigInteger, Identity(), nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
