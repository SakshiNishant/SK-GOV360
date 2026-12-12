"""Append-only consent ledger persistence and fail-closed consent evaluation."""
from datetime import datetime, timezone
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.contracts.events import NotificationChannel, NotificationConsent
from app.models.notification_consent import NotificationConsentRecord
from app.services.audit import create_audit_log


class NotificationConsentLedgerRepository:
    """Latest applicable consent wins; absent/expired consent is UNKNOWN."""
    def __init__(self, db: Session):
        self.db = db

    def record_consent(
        self, *, recipient_user_id: UUID, channel: NotificationChannel,
        consent_status: str, source: str, evidence_ref: str,
        recorded_by_id: UUID, effective_at: datetime,
        expires_at: datetime | None = None,
    ) -> UUID:
        if consent_status not in {"allowed", "denied", "revoked"}:
            raise ValueError("Unsupported notification consent status")
        if not isinstance(effective_at, datetime) or effective_at.tzinfo is None:
            raise ValueError("Consent effective_at must be timezone-aware")
        if expires_at is not None and (
            not isinstance(expires_at, datetime) or expires_at.tzinfo is None or expires_at <= effective_at
        ):
            raise ValueError("Consent expiry must be later than its effective time")
        if not isinstance(source, str) or not 2 <= len(source.strip()) <= 80:
            raise ValueError("Consent source is invalid")
        if not isinstance(evidence_ref, str) or not 8 <= len(evidence_ref.strip()) <= 160:
            raise ValueError("Consent evidence reference is invalid")
        row = NotificationConsentRecord(
            recipient_user_id=recipient_user_id, channel=channel.value,
            consent_status=consent_status, source=source.strip(),
            evidence_ref=evidence_ref.strip(), recorded_by_id=recorded_by_id,
            effective_at=effective_at, expires_at=expires_at,
        )
        self.db.add(row)
        self.db.flush()
        create_audit_log(
            self.db, recorded_by_id, "NOTIFICATION_CONSENT_RECORDED", "NOTIFICATIONS",
            record_id=str(row.id), description="Notification consent ledger entry recorded",
            event_category="NOTIFICATION", target_type="NOTIFICATION_CONSENT",
            target_id=str(row.id), event_metadata={
                "channel": channel.value, "consent_status": consent_status,
            },
        )
        self.db.commit()
        return row.id

    def get_consent(
        self, recipient_user_id: UUID, channel: NotificationChannel
    ) -> NotificationConsent:
        now = datetime.now(timezone.utc)
        statement = (
            select(
                NotificationConsentRecord.consent_status,
                NotificationConsentRecord.expires_at,
            )
            .where(
                NotificationConsentRecord.recipient_user_id == recipient_user_id,
                NotificationConsentRecord.channel == channel.value,
                NotificationConsentRecord.effective_at <= now,
            )
            .order_by(
                NotificationConsentRecord.effective_at.desc(),
                NotificationConsentRecord.recorded_order.desc(),
                NotificationConsentRecord.created_at.desc(),
                NotificationConsentRecord.id.desc(),
            )
            .limit(1)
        )
        row = self.db.execute(statement).one_or_none()
        if row is None:
            return NotificationConsent.UNKNOWN
        status, expires_at = row
        if status in {"denied", "revoked"}:
            return NotificationConsent.DENIED
        if status != "allowed":
            return NotificationConsent.UNKNOWN
        now = datetime.now(timezone.utc)
        if expires_at is not None and expires_at <= now:
            return NotificationConsent.UNKNOWN
        return NotificationConsent.ALLOWED
