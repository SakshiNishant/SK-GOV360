from uuid import uuid4

import pytest

from app.contracts.api import ServiceError
from app.contracts.events import NotificationConsent, NotificationIntent
from app.services.notification_intents import NotificationIntentService


def intent():
    return NotificationIntent(
        idempotency_key="grievance-123-status-v1",
        recipient_user_id=uuid4(),
        channel="in_app",
        template_key="grievance.status_changed",
        locale="mr",
        related_resource_type="grievance",
        related_resource_id=uuid4(),
        requested_by_id=uuid4(),
        correlation_id="req-123",
    )


class FakeConsent:
    def __init__(self, value):
        self.value = value
        self.calls = 0

    def get_consent(self, recipient_user_id, channel):
        self.calls += 1
        return self.value


class FakeRepository:
    def __init__(self, result=True):
        self.result = result
        self.calls = []

    def enqueue_once(self, notification_intent, audit_event):
        self.calls.append((notification_intent, audit_event))
        return self.result


class FakeAuditSink:
    def __init__(self, fail=False):
        self.fail = fail
        self.events = []

    def write(self, event):
        if self.fail:
            raise RuntimeError("audit unavailable")
        self.events.append(event)


def test_intent_enqueues_only_after_affirmative_consent_and_bundles_audit():
    repository = FakeRepository()
    consent = FakeConsent(NotificationConsent.ALLOWED)
    audit = FakeAuditSink()

    result = NotificationIntentService(repository, consent, audit).enqueue(intent())

    assert result is True
    assert consent.calls == 1
    queued_intent, event = repository.calls[0]
    assert queued_intent.channel.value == "in_app"
    assert event.action == "NOTIFICATION_INTENT_ENQUEUE"
    assert "recipient_user_id" not in event.metadata


@pytest.mark.parametrize(
    "decision,expected_status",
    [(NotificationConsent.DENIED, 403), (NotificationConsent.UNKNOWN, 503)],
)
def test_missing_or_denied_consent_never_enqueues(decision, expected_status):
    repository = FakeRepository()
    audit = FakeAuditSink()

    with pytest.raises(ServiceError) as error:
        NotificationIntentService(repository, FakeConsent(decision), audit).enqueue(intent())

    assert error.value.to_http_exception().status_code == expected_status
    assert repository.calls == []
    assert len(audit.events) == 1
    assert audit.events[0].outcome.value == "BLOCKED"


def test_audit_failure_blocks_enqueue():
    repository = FakeRepository()
    service = NotificationIntentService(
        repository,
        FakeConsent(NotificationConsent.DENIED),
        FakeAuditSink(fail=True),
    )

    with pytest.raises(RuntimeError, match="audit unavailable"):
        service.enqueue(intent())
    assert repository.calls == []


def test_duplicate_idempotency_result_is_returned_without_second_send():
    repository = FakeRepository(result=False)
    service = NotificationIntentService(
        repository,
        FakeConsent(NotificationConsent.ALLOWED),
        FakeAuditSink(),
    )

    assert service.enqueue(intent()) is False
    assert len(repository.calls) == 1
