from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

from app.contracts.events import NotificationChannel, NotificationConsent
from app.models.notification_consent import NotificationConsentRecord
from app.repositories.notification_consent import NotificationConsentLedgerRepository


class _Result:
    def __init__(self, row):
        self.row = row

    def one_or_none(self):
        return self.row


class _Session:
    def __init__(self, row):
        self.row = row
        self.statement = None

    def execute(self, statement):
        self.statement = statement
        return _Result(self.row)


def _repo(status, expires_at=None):
    session = _Session((status, expires_at) if status is not None else None)
    return NotificationConsentLedgerRepository(session), session


def test_missing_consent_is_unknown_and_query_is_scoped_to_user_and_channel():
    user_id = uuid4()
    repo, session = _repo(None)

    assert repo.get_consent(user_id, NotificationChannel.WHATSAPP) is NotificationConsent.UNKNOWN
    sql = str(session.statement)
    assert "notification_consent_records.recipient_user_id" in sql
    assert "notification_consent_records.channel" in sql
    assert "notification_consent_records.effective_at" in sql
    assert "notification_consent_records.recorded_order" in sql


def test_affirmative_nonexpired_consent_is_allowed():
    repo, _ = _repo("allowed", datetime.now(timezone.utc) + timedelta(days=1))
    assert repo.get_consent(uuid4(), NotificationChannel.WHATSAPP) is NotificationConsent.ALLOWED


def test_affirmative_without_expiry_is_allowed():
    repo, _ = _repo("allowed")
    assert repo.get_consent(uuid4(), NotificationChannel.WHATSAPP) is NotificationConsent.ALLOWED


def test_expired_consent_returns_unknown_not_allowed():
    repo, _ = _repo("allowed", datetime.now(timezone.utc) - timedelta(seconds=1))
    assert repo.get_consent(uuid4(), NotificationChannel.WHATSAPP) is NotificationConsent.UNKNOWN


def test_denied_and_revoked_consent_are_denied():
    denied, _ = _repo("denied")
    revoked, _ = _repo("revoked")
    assert denied.get_consent(uuid4(), NotificationChannel.WHATSAPP) is NotificationConsent.DENIED
    assert revoked.get_consent(uuid4(), NotificationChannel.WHATSAPP) is NotificationConsent.DENIED


def test_unknown_database_status_fails_closed():
    repo, _ = _repo("unexpected")
    assert repo.get_consent(uuid4(), NotificationChannel.WHATSAPP) is NotificationConsent.UNKNOWN


def test_consent_record_model_has_no_contact_or_message_content_fields():
    columns = set(NotificationConsentRecord.__table__.columns.keys())
    assert columns == {
        "id", "recipient_user_id", "channel", "consent_status", "source",
        "evidence_ref", "recorded_by_id", "effective_at", "recorded_order", "expires_at", "created_at",
    }
    assert "mobile" not in columns
    assert "message_body" not in columns
    assert NotificationConsentRecord.__table__.c.recorded_order.identity is not None


def test_record_consent_is_append_only_and_audited(monkeypatch):
    from app.repositories import notification_consent as module
    user_id, actor_id = uuid4(), uuid4()
    session = _WriteSession()
    audits = []
    monkeypatch.setattr(module, "create_audit_log", lambda db, *args, **kwargs: audits.append((db, args, kwargs)))
    repo = NotificationConsentLedgerRepository(session)
    record_id = repo.record_consent(
        recipient_user_id=user_id, channel=NotificationChannel.WHATSAPP,
        consent_status="allowed", source="verified_web_form",
        evidence_ref="evidence:record:0001", recorded_by_id=actor_id,
        effective_at=datetime.now(timezone.utc),
    )
    assert record_id is not None
    assert session.added.consent_status == "allowed"
    assert session.added.evidence_ref == "evidence:record:0001"
    assert session.committed is True
    assert len(audits) == 1
    assert audits[0][2]["event_metadata"] == {
        "channel": "whatsapp", "consent_status": "allowed"
    }


def test_record_consent_rejects_naive_timestamps():
    repo = NotificationConsentLedgerRepository(_WriteSession())
    try:
        repo.record_consent(
            recipient_user_id=uuid4(), channel=NotificationChannel.WHATSAPP,
            consent_status="allowed", source="web_form", evidence_ref="evidence:0002",
            recorded_by_id=uuid4(), effective_at=datetime.now(),
        )
    except ValueError as exc:
        assert "timezone-aware" in str(exc)
    else:
        raise AssertionError("naive consent timestamp accepted")


def test_record_consent_rejects_expiry_before_effective_time():
    now = datetime.now(timezone.utc)
    repo = NotificationConsentLedgerRepository(_WriteSession())
    try:
        repo.record_consent(
            recipient_user_id=uuid4(), channel=NotificationChannel.WHATSAPP,
            consent_status="allowed", source="web_form", evidence_ref="evidence:0003",
            recorded_by_id=uuid4(), effective_at=now, expires_at=now,
        )
    except ValueError as exc:
        assert "expiry" in str(exc)
    else:
        raise AssertionError("invalid consent expiry accepted")


class _WriteSession:
    def __init__(self):
        self.added = None
        self.committed = False
    def add(self, value): self.added = value
    def flush(self): self.added.id = uuid4()
    def commit(self): self.committed = True
