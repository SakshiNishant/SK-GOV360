"""PostgreSQL concurrency tests for the isolated notification outbox.

Run only after the reviewed migration is applied to sk_gov360_test:
SK_GOV360_RUN_NOTIFICATION_PG_TESTS=1
"""
import asyncio
import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.orm import sessionmaker

from app.models import User
from app.models.notification_outbox import NotificationOutbox
from app.repositories.notification_delivery import PostgresNotificationDeliveryStore

pytestmark = pytest.mark.skipif(
    os.getenv("SK_GOV360_RUN_NOTIFICATION_PG_TESTS") != "1",
    reason="Set SK_GOV360_RUN_NOTIFICATION_PG_TESTS=1 after isolated DB migration.",
)


@pytest.fixture
def notification_pg(postgres_engine):
    with postgres_engine.connect() as connection:
        actual = connection.execute(text("SELECT current_database()")).scalar_one()
        if actual != "sk_gov360_test":
            raise RuntimeError(f"Unsafe notification PostgreSQL target: {actual}")
        exists = connection.execute(text(
            "SELECT to_regclass('research.notification_outbox') IS NOT NULL"
        )).scalar_one()
        if not exists:
            pytest.skip("Apply notification delivery migration to isolated test DB first.")
    factory = sessionmaker(bind=postgres_engine, autoflush=False, expire_on_commit=False)
    with factory() as db:
        db.execute(update(NotificationOutbox).where(
            NotificationOutbox.status.in_(("queued", "processing"))
        ).values(status="cancelled", worker_id=None, lease_expires_at=None))
        user = User(full_name="Notification test", username=f"notification_{uuid4().hex}",
                    password_hash="not-a-real-password-hash", is_active=True)
        db.add(user)
        db.flush()
        row = NotificationOutbox(
            idempotency_key=f"notification-test:{uuid4()}",
            recipient_user_id=user.id, channel="whatsapp",
            template_key="office_task_update", locale="mr",
            related_resource_type="office_task", related_resource_id=uuid4(),
            requested_by_id=user.id, correlation_id=f"test:{uuid4()}",
            status="queued", next_attempt_at=datetime.now(timezone.utc),
        )
        db.add(row)
        db.commit()
        row_id, user_id = row.id, user.id
    return {"factory": factory, "store": PostgresNotificationDeliveryStore(factory),
            "row_id": row_id, "user_id": user_id}


@pytest.mark.anyio
async def test_two_workers_cannot_claim_the_same_notification(notification_pg):
    store = notification_pg["store"]
    first, second = await asyncio.gather(
        asyncio.to_thread(store.claim_next, "notification-worker-a"),
        asyncio.to_thread(store.claim_next, "notification-worker-b"),
    )
    claims = [claim for claim in (first, second) if claim is not None]
    assert len(claims) == 1
    assert claims[0]["id"] == notification_pg["row_id"]
    assert store.failed(claims[0], "TEST_DONE", retryable=False) is True


def test_expired_worker_lease_becomes_outcome_unknown_not_requeued(notification_pg):
    store, factory = notification_pg["store"], notification_pg["factory"]
    claim = store.claim_next("notification-expired-worker")
    assert claim is not None
    with factory() as db:
        db.execute(update(NotificationOutbox).where(
            NotificationOutbox.id == claim["id"]
        ).values(lease_expires_at=datetime(2000, 1, 1, tzinfo=timezone.utc)))
        db.commit()
    assert store.recover_expired() == 1
    assert store.delivered(claim, "wamid.must-not-accept") is False
    with factory() as db:
        row = db.get(NotificationOutbox, claim["id"])
        assert row.status == "outcome_unknown"
        assert row.provider_message_id is None


def test_live_fenced_transition_is_audited_atomically(notification_pg):
    store, factory = notification_pg["store"], notification_pg["factory"]
    claim = store.claim_next("notification-audit-worker")
    assert claim is not None
    assert store.delivered(claim, "wamid.audit_test_123") is True
    with factory() as db:
        row = db.get(NotificationOutbox, claim["id"])
        assert row.status == "delivered"
        assert row.provider_message_id == "wamid.audit_test_123"
        count = db.execute(text(
            "SELECT count(*) FROM audit.audit_logs WHERE target_type='NOTIFICATION_OUTBOX' AND target_id=:id"
        ), {"id": str(claim["id"])}).scalar_one()
        assert count == 1


def test_otp_verification_persists_only_encrypted_destination(notification_pg):
    from app.repositories.whatsapp_contact import WhatsAppContactRepository
    from app.services.whatsapp_contact import WhatsAppContactCipher, WhatsAppContactVerificationService
    from datetime import datetime, timezone

    class Sender:
        def send_verification_code(self, number, otp):
            self.sent = (number, otp)

    factory = notification_pg["factory"]
    cipher = WhatsAppContactCipher(b"a" * 32, b"b" * 32)
    sender = Sender()
    number = "+91" + str(uuid4().int % 10**10).zfill(10)
    with factory() as db:
        repository = WhatsAppContactRepository(db)
        service = WhatsAppContactVerificationService(
            repository, cipher, sender,
            clock=lambda: datetime.now(timezone.utc),
        )
        challenge_id = service.begin(notification_pg["user_id"], number)
        assert service.verify(notification_pg["user_id"], challenge_id, sender.sent[1],
                               notification_pg["user_id"]) is True
        encrypted = repository.get_verified_encrypted(notification_pg["user_id"])
        assert encrypted != number.encode()
        assert cipher.decrypt(notification_pg["user_id"], bytes(encrypted)) == number


def test_consent_ledger_is_append_only_and_future_revocation_is_not_yet_effective(notification_pg):
    from app.contracts.events import NotificationChannel, NotificationConsent
    from app.repositories.notification_consent import NotificationConsentLedgerRepository

    factory = notification_pg["factory"]
    recipient = notification_pg["user_id"]
    now = datetime.now(timezone.utc)
    with factory() as db:
        repo = NotificationConsentLedgerRepository(db)
        repo.record_consent(
            recipient_user_id=recipient, channel=NotificationChannel.WHATSAPP,
            consent_status="allowed", source="verified_web_form",
            evidence_ref=f"evidence:{uuid4()}", recorded_by_id=recipient,
            effective_at=now,
        )
        assert repo.get_consent(recipient, NotificationChannel.WHATSAPP) is NotificationConsent.ALLOWED
        repo.record_consent(
            recipient_user_id=recipient, channel=NotificationChannel.WHATSAPP,
            consent_status="revoked", source="user_revocation",
            evidence_ref=f"evidence:{uuid4()}", recorded_by_id=recipient,
            effective_at=now + timedelta(hours=1),
        )
        assert repo.get_consent(recipient, NotificationChannel.WHATSAPP) is NotificationConsent.ALLOWED
        repo.record_consent(
            recipient_user_id=recipient, channel=NotificationChannel.WHATSAPP,
            consent_status="revoked", source="user_revocation",
            evidence_ref=f"evidence:{uuid4()}", recorded_by_id=recipient,
            effective_at=datetime.now(timezone.utc),
        )
        assert repo.get_consent(recipient, NotificationChannel.WHATSAPP) is NotificationConsent.DENIED
