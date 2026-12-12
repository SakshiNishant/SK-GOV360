"""Fenced PostgreSQL outbox and verified-contact persistence."""
from datetime import datetime, timedelta, timezone
from uuid import UUID
from sqlalchemy import select, update, func
from sqlalchemy.orm import Session
from app.contracts.events import NotificationIntent
from app.models.notification_outbox import NotificationOutbox
from app.models.notification_delivery import WhatsAppContact
from app.models.identity import User


class PostgresNotificationDeliveryStore:
    def __init__(self, session_factory):
        self._session_factory = session_factory

    def claim_next(self, worker_id: str, lease_seconds: int = 120):
        with self._session_factory() as db:
            now = datetime.now(timezone.utc)
            row = db.execute(
                select(NotificationOutbox)
                .where(NotificationOutbox.channel == "whatsapp",
                       NotificationOutbox.status == "queued",
                       NotificationOutbox.next_attempt_at <= now)
                .order_by(NotificationOutbox.created_at, NotificationOutbox.id)
                .with_for_update(skip_locked=True).limit(1)
            ).scalar_one_or_none()
            if row is None:
                db.commit()
                return None
            row.status = "processing"
            row.worker_id = worker_id
            row.lease_generation += 1
            row.lease_expires_at = now + timedelta(seconds=lease_seconds)
            row.attempts += 1
            db.commit()
            return {
                "id": row.id, "recipient_user_id": row.recipient_user_id,
                "channel": row.channel, "template_key": row.template_key,
                "locale": row.locale, "related_resource_type": row.related_resource_type,
                "related_resource_id": row.related_resource_id, "requested_by_id": row.requested_by_id,
                "correlation_id": row.correlation_id, "idempotency_key": row.idempotency_key,
                "worker_id": worker_id, "lease_generation": row.lease_generation,
            }

    def verified_contact(self, recipient_user_id: UUID):
        with self._session_factory() as db:
            row = db.execute(select(WhatsAppContact.encrypted_e164)
                .join(User, User.id == WhatsAppContact.recipient_user_id)
                .where(
                    WhatsAppContact.recipient_user_id == recipient_user_id,
                    WhatsAppContact.verification_status == "verified",
                    WhatsAppContact.verified_at.is_not(None),
                    User.is_active.is_(True),
                ).order_by(WhatsAppContact.verified_at.desc()).limit(1)).scalar_one_or_none()
            return bytes(row) if row is not None else None

    def get_verified_encrypted(self, recipient_user_id: UUID):
        return self.verified_contact(recipient_user_id)

    def _transition(self, claim, values):
        from app.services.audit import create_audit_log
        with self._session_factory() as db:
            row = db.scalar(select(NotificationOutbox).where(
                NotificationOutbox.id == claim["id"],
                NotificationOutbox.status == "processing",
                NotificationOutbox.worker_id == claim["worker_id"],
                NotificationOutbox.lease_generation == claim["lease_generation"],
                NotificationOutbox.lease_expires_at > func.clock_timestamp(),
            ).with_for_update())
            if row is None:
                db.rollback()
                return False
            values = dict(values)
            requested_status = values.pop("status", None)
            if requested_status == "retry_or_failed":
                requested_status = "queued" if row.attempts < row.max_attempts else "failed"
            for key, value in values.items():
                setattr(row, key, value)
            if requested_status is not None:
                row.status = requested_status
            action = "NOTIFICATION_DELIVERY_" + str(row.status).upper()
            create_audit_log(
                db, None, action, "NOTIFICATIONS",
                record_id=str(row.id), description="Notification delivery state changed",
                event_category="NOTIFICATION", target_type="NOTIFICATION_OUTBOX",
                target_id=str(row.id), request_id=row.correlation_id,
                event_metadata={"status": row.status, "error_code": row.error_code},
            )
            db.commit()
            return True

    def delivered(self, claim, provider_message_id: str):
        return self._transition(claim, {
            "status": "delivered", "provider_message_id": provider_message_id,
            "delivered_at": datetime.now(timezone.utc), "worker_id": None, "lease_expires_at": None,
        })

    def outcome_unknown(self, claim):
        return self._transition(claim, {
            "status": "outcome_unknown", "error_code": "PROVIDER_OUTCOME_UNKNOWN",
            "worker_id": None, "lease_expires_at": None,
        })

    def failed(self, claim, error_code: str, *, retryable: bool):
        now = datetime.now(timezone.utc)
        if retryable:
            return self._transition(claim, {
                "status": "retry_or_failed",
                "next_attempt_at": now + timedelta(minutes=5),
                "error_code": error_code, "worker_id": None, "lease_expires_at": None,
            })
        return self._transition(claim, {
            "status": "failed", "error_code": error_code,
            "worker_id": None, "lease_expires_at": None,
        })

    def recover_expired(self, limit: int = 100) -> int:
        """Never resend a job after its worker lease expires: provider outcome is ambiguous."""
        from app.services.audit import create_audit_log
        with self._session_factory() as db:
            rows = db.scalars(select(NotificationOutbox).where(
                NotificationOutbox.status == "processing",
                NotificationOutbox.lease_expires_at <= func.clock_timestamp(),
            ).order_by(NotificationOutbox.lease_expires_at)
             .with_for_update(skip_locked=True).limit(limit)).all()
            for row in rows:
                row.status = "outcome_unknown"
                row.error_code = "WORKER_LEASE_EXPIRED"
                row.worker_id = None
                row.lease_expires_at = None
                create_audit_log(
                    db, None, "NOTIFICATION_DELIVERY_OUTCOME_UNKNOWN", "NOTIFICATIONS",
                    record_id=str(row.id), description="Notification worker lease expired",
                    event_category="NOTIFICATION", target_type="NOTIFICATION_OUTBOX",
                    target_id=str(row.id), request_id=row.correlation_id,
                    event_metadata={"status": "outcome_unknown", "error_code": "WORKER_LEASE_EXPIRED"},
                )
            db.commit()
            return len(rows)

    def cancel_queued(self, notification_id: UUID, actor_id: UUID) -> bool:
        from app.services.audit import create_audit_log
        with self._session_factory() as db:
            row = db.scalar(select(NotificationOutbox).where(
                NotificationOutbox.id == notification_id,
                NotificationOutbox.status == "queued",
            ).with_for_update())
            if row is None:
                db.rollback()
                return False
            row.status = "cancelled"
            row.error_code = "CANCELLED_BY_OPERATOR"
            create_audit_log(
                db, actor_id, "NOTIFICATION_DELIVERY_CANCELLED", "NOTIFICATIONS",
                record_id=str(row.id), description="Queued notification cancelled",
                event_category="NOTIFICATION", target_type="NOTIFICATION_OUTBOX",
                target_id=str(row.id), request_id=row.correlation_id,
                event_metadata={"status": "cancelled"},
            )
            db.commit()
            return True
