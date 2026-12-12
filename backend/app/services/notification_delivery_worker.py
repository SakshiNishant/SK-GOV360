"""One-message-at-a-time WhatsApp delivery worker; disabled unless explicitly enabled."""
from dataclasses import dataclass
from uuid import UUID
from app.contracts.events import NotificationChannel, NotificationIntent, NotificationConsent
from app.repositories.notification_consent import NotificationConsentLedgerRepository
from app.services.whatsapp_cloud import WhatsAppDeliveryError


@dataclass(frozen=True)
class DeliveryClaim:
    id: UUID
    recipient_user_id: UUID
    channel: str
    template_key: str
    locale: str
    related_resource_type: str
    related_resource_id: UUID
    requested_by_id: UUID | None
    correlation_id: str
    idempotency_key: str
    worker_id: str
    lease_generation: int


class NotificationDeliveryWorker:
    def __init__(self, store, consent_provider, adapter, *, enabled: bool = False):
        self.store, self.consent_provider, self.adapter, self.enabled = store, consent_provider, adapter, enabled

    def process_one(self, worker_id: str) -> bool:
        if not self.enabled:
            return False
        raw = self.store.claim_next(worker_id)
        if raw is None:
            return False
        claim = DeliveryClaim(**raw)
        fence = raw
        try:
            consent = self.consent_provider.get_consent(claim.recipient_user_id, NotificationChannel.WHATSAPP)
        except Exception:
            self.store.failed(fence, "CONSENT_LOOKUP_FAILED", retryable=False)
            return True
        if consent is not NotificationConsent.ALLOWED:
            self.store.failed(fence, "CONSENT_NOT_CURRENT", retryable=False)
            return True
        intent = NotificationIntent(
            idempotency_key=claim.idempotency_key, recipient_user_id=claim.recipient_user_id,
            channel=NotificationChannel.WHATSAPP, template_key=claim.template_key,
            locale=claim.locale, related_resource_type=claim.related_resource_type,
            related_resource_id=claim.related_resource_id, requested_by_id=claim.requested_by_id,
            correlation_id=claim.correlation_id,
        )
        try:
            provider_id = self.adapter.deliver(intent)
        except WhatsAppDeliveryError as exc:
            if exc.outcome_unknown:
                self.store.outcome_unknown(fence)
            else:
                self.store.failed(
                    fence, "WHATSAPP_PROVIDER_REJECTED",
                    retryable=exc.retryable,
                )
            return True
        except Exception:
            # Unknown adapter/transport failures are never blindly retried.
            self.store.outcome_unknown(fence)
            return True
        self.store.delivered(fence, provider_id)
        return True
