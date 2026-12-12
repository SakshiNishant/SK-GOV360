from uuid import uuid4
import pytest
from app.contracts.events import NotificationConsent
from app.services.notification_delivery_worker import NotificationDeliveryWorker


def claim():
    return {
        "id": uuid4(), "recipient_user_id": uuid4(), "channel": "whatsapp",
        "template_key": "office_task_update", "locale": "mr",
        "related_resource_type": "office_task", "related_resource_id": uuid4(),
        "requested_by_id": uuid4(), "correlation_id": "test-correlation",
        "idempotency_key": "notify:test:123456", "worker_id": "worker-a",
        "lease_generation": 1,
    }


class Store:
    def __init__(self):
        self.claim = claim()
        self.transitions = []
    def claim_next(self, worker_id):
        self.claim["worker_id"] = worker_id
        return self.claim
    def delivered(self, claim, provider_id): self.transitions.append(("delivered", provider_id)); return True
    def failed(self, claim, code, *, retryable): self.transitions.append(("failed", code, retryable)); return True
    def outcome_unknown(self, claim): self.transitions.append(("outcome_unknown",)); return True


class Consent:
    def __init__(self, value): self.value = value
    def get_consent(self, *args): return self.value


class Adapter:
    def __init__(self, result="wamid.test_123"): self.result = result
    def deliver(self, intent):
        if isinstance(self.result, Exception): raise self.result
        return self.result


def test_worker_disabled_never_claims_or_sends():
    store = Store()
    worker = NotificationDeliveryWorker(store, Consent(NotificationConsent.ALLOWED), Adapter(), enabled=False)
    assert worker.process_one("worker-a") is False
    assert store.transitions == []


def test_worker_requires_current_affirmative_consent():
    store = Store()
    worker = NotificationDeliveryWorker(store, Consent(NotificationConsent.UNKNOWN), Adapter(), enabled=True)
    assert worker.process_one("worker-a") is True
    assert store.transitions == [("failed", "CONSENT_NOT_CURRENT", False)]


def test_worker_marks_provider_message_id_as_delivered():
    store = Store()
    worker = NotificationDeliveryWorker(store, Consent(NotificationConsent.ALLOWED), Adapter(), enabled=True)
    assert worker.process_one("worker-a") is True
    assert store.transitions == [("delivered", "wamid.test_123")]


def test_worker_never_retries_ambiguous_provider_outcome():
    from app.services.whatsapp_cloud import WhatsAppDeliveryError
    store = Store()
    adapter = Adapter(WhatsAppDeliveryError("provider outcome is unknown", outcome_unknown=True))
    worker = NotificationDeliveryWorker(store, Consent(NotificationConsent.ALLOWED), adapter, enabled=True)
    assert worker.process_one("worker-a") is True
    assert store.transitions == [("outcome_unknown",)]


def test_consent_lookup_error_fails_closed():
    class BrokenConsent:
        def get_consent(self, *args): raise RuntimeError("db unavailable")
    store = Store()
    worker = NotificationDeliveryWorker(store, BrokenConsent(), Adapter(), enabled=True)
    assert worker.process_one("worker-a") is True
    assert store.transitions == [("failed", "CONSENT_LOOKUP_FAILED", False)]


def test_worker_retries_only_provider_confirmed_rate_limit():
    from app.services.whatsapp_cloud import WhatsAppDeliveryError
    store = Store()
    adapter = Adapter(WhatsAppDeliveryError("rate limited", retryable=True))
    worker = NotificationDeliveryWorker(store, Consent(NotificationConsent.ALLOWED), adapter, enabled=True)
    assert worker.process_one("worker-a") is True
    assert store.transitions == [("failed", "WHATSAPP_PROVIDER_REJECTED", True)]
