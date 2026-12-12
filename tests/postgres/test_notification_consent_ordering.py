from datetime import datetime, timezone

from sqlalchemy import select

from app.contracts.events import NotificationChannel, NotificationConsent
from app.models import NotificationConsentRecord
from app.repositories.notification_consent import NotificationConsentLedgerRepository


def test_latest_record_wins_when_effective_timestamps_are_identical(
    postgres_context,
):
    db = postgres_context["db"]
    user_id = postgres_context["admin_user"].id
    effective_at = datetime(2026, 12, 11, 12, 0, 0, tzinfo=timezone.utc)
    repository = NotificationConsentLedgerRepository(db)

    allowed_id = repository.record_consent(
        recipient_user_id=user_id,
        channel=NotificationChannel.WHATSAPP,
        consent_status="allowed",
        source="authenticated_portal_test",
        evidence_ref="consent-order:allowed",
        recorded_by_id=user_id,
        effective_at=effective_at,
    )
    revoked_id = repository.record_consent(
        recipient_user_id=user_id,
        channel=NotificationChannel.WHATSAPP,
        consent_status="revoked",
        source="authenticated_portal_test",
        evidence_ref="consent-order:revoked",
        recorded_by_id=user_id,
        effective_at=effective_at,
    )

    rows = db.scalars(
        select(NotificationConsentRecord)
        .where(
            NotificationConsentRecord.recipient_user_id == user_id,
            NotificationConsentRecord.evidence_ref.in_(
                ["consent-order:allowed", "consent-order:revoked"]
            ),
        )
        .order_by(NotificationConsentRecord.recorded_order)
    ).all()
    assert [row.consent_status for row in rows] == ["allowed", "revoked"]
    assert rows[0].id == allowed_id
    assert rows[1].id == revoked_id
    assert rows[1].recorded_order > rows[0].recorded_order

    assert (
        repository.get_consent(user_id, NotificationChannel.WHATSAPP)
        is NotificationConsent.DENIED
    )
