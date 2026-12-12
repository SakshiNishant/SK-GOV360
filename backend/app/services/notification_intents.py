"""Consent-gated notification intent service; no provider or DB assumptions."""

from app.contracts.api import ServiceError, ServiceErrorCode
from app.contracts.audit import AuditEvent, AuditOutcome, AuditSeverity
from app.contracts.events import (
    NotificationConsent,
    NotificationConsentProvider,
    NotificationIntent,
    NotificationIntentRepository,
)


class NotificationIntentService:
    """Enqueue only with affirmative consent and an atomic audit/outbox adapter."""

    def __init__(
        self,
        repository: NotificationIntentRepository,
        consent_provider: NotificationConsentProvider,
        audit_sink,
    ):
        self.repository = repository
        self.consent_provider = consent_provider
        self.audit_sink = audit_sink

    def enqueue(self, intent: NotificationIntent) -> bool:
        try:
            consent = self.consent_provider.get_consent(
                intent.recipient_user_id,
                intent.channel,
            )
        except Exception as exc:
            self._audit_blocked(intent, "CONSENT_LOOKUP_FAILED")
            raise ServiceError(
                ServiceErrorCode.UNAVAILABLE,
                "Notification consent could not be verified.",
            ) from exc

        if consent is NotificationConsent.DENIED:
            self._audit_blocked(intent, "CONSENT_DENIED")
            raise ServiceError(
                ServiceErrorCode.FORBIDDEN,
                "Notification consent is required.",
            )
        if consent is not NotificationConsent.ALLOWED:
            self._audit_blocked(intent, "CONSENT_UNKNOWN")
            raise ServiceError(
                ServiceErrorCode.UNAVAILABLE,
                "Notification consent could not be verified.",
            )

        event = AuditEvent(
            actor_id=intent.requested_by_id,
            action="NOTIFICATION_INTENT_ENQUEUE",
            module="NOTIFICATIONS",
            outcome=AuditOutcome.SUCCESS,
            severity=AuditSeverity.INFO,
            target_type="NOTIFICATION_INTENT",
            target_id=intent.idempotency_key,
            request_id=intent.correlation_id,
            event_category="NOTIFICATION",
            metadata={
                "channel": intent.channel.value,
                "template_key": intent.template_key,
                "related_resource_type": intent.related_resource_type,
            },
        )
        # Repository contract requires intent + audit to share one transaction.
        # Delivery is deliberately separate and is not implemented here.
        return self.repository.enqueue_once(intent, event)

    def _audit_blocked(self, intent: NotificationIntent, reason: str) -> None:
        event = AuditEvent(
            actor_id=intent.requested_by_id,
            action="NOTIFICATION_INTENT_BLOCKED",
            module="NOTIFICATIONS",
            outcome=AuditOutcome.BLOCKED,
            severity=AuditSeverity.WARNING,
            target_type="NOTIFICATION_INTENT",
            target_id=intent.idempotency_key,
            request_id=intent.correlation_id,
            event_category="NOTIFICATION",
            metadata={
                "channel": intent.channel.value,
                "template_key": intent.template_key,
                "reason": reason,
            },
        )
        # Audit failure propagates; a blocked intent is never enqueued.
        self.audit_sink.write(event)
