import base64
import secrets
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.core.config import Settings, settings
from app.schemas.grievance import GrievanceCreate, GrievanceUpdate
from app.services.grievance import GrievanceService
from app.services.grievance_crypto import GrievanceCipher, GrievanceCryptoError


def _test_key() -> str:
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii").rstrip("=")


class FakeDB:
    def rollback(self):
        pass


class FakeGrievanceRepository:
    def __init__(self):
        self.db = FakeDB()
        self.item = None
        self.constituency = SimpleNamespace(is_active=True)
        self.area = SimpleNamespace(constituency_id=None, is_active=True)
        self.department = SimpleNamespace(is_active=True)
        self.user = SimpleNamespace(is_active=True)

    def get_constituency(self, _id):
        return self.constituency

    def get_area(self, _id):
        return self.area

    def get_department(self, _id):
        return self.department

    def get_user(self, _id):
        return self.user

    def add(self, item):
        item.id = uuid4()
        item.created_at = datetime.now(timezone.utc)
        item.updated_at = item.created_at
        item.status = "submitted"
        self.item = item
        return item

    def get(self, _id):
        return self.item

    def get_for_update(self, _id):
        return self.item

    def flush(self):
        pass


def _payload(**overrides):
    values = {
        "constituency_id": uuid4(),
        "category": "water_supply",
        "citizen_name": "नागरिक नाव",
        "citizen_mobile": "+91 98765 43210",
        "subject": "पाणीपुरवठा",
        "description": "एका वस्तीमध्ये पाणी येत नाही.",
    }
    values.update(overrides)
    return GrievanceCreate(**values)


def test_settings_allow_application_start_without_grievance_key():
    configured = Settings(
        DB_PASSWORD="test-only",
        JWT_SECRET_KEY="test-only",
        RATE_LIMIT_HMAC_KEY="test-only",
    )

    assert configured.GRIEVANCE_ENCRYPTION_KEY is None


def test_settings_repr_does_not_disclose_grievance_key():
    key = _test_key()
    configured = Settings(
        DB_PASSWORD="test-only",
        JWT_SECRET_KEY="test-only",
        RATE_LIMIT_HMAC_KEY="test-only",
        GRIEVANCE_ENCRYPTION_KEY=key,
    )

    assert key not in repr(configured)


def test_cipher_round_trip_unicode_and_randomized_envelopes(monkeypatch):
    monkeypatch.setattr(settings, "GRIEVANCE_ENCRYPTION_KEY", _test_key())
    cipher = GrievanceCipher.from_settings()
    value = {"citizen_name": "नागरिक", "mobile": "+919876543210"}

    first = cipher.encrypt_json(value, "contact")
    second = cipher.encrypt_json(value, "contact")

    assert first != second
    assert b"9876543210" not in first
    assert cipher.decrypt_json(first, "contact") == value
    assert repr(cipher) == "GrievanceCipher()"


def test_cipher_rejects_wrong_purpose_tampering_and_unknown_version(monkeypatch):
    monkeypatch.setattr(settings, "GRIEVANCE_ENCRYPTION_KEY", _test_key())
    cipher = GrievanceCipher.from_settings()
    encrypted = cipher.encrypt_json({"subject": "private"}, "content")

    with pytest.raises(GrievanceCryptoError):
        cipher.decrypt_json(encrypted, "contact")

    tampered = encrypted[:-1] + bytes([encrypted[-1] ^ 1])
    with pytest.raises(GrievanceCryptoError):
        cipher.decrypt_json(tampered, "content")

    with pytest.raises(GrievanceCryptoError):
        cipher.decrypt_json(b"\x02" + encrypted[1:], "content")


@pytest.mark.parametrize("bad_key", ["", "not-base64!", "AA"])
def test_cipher_rejects_missing_or_malformed_keys_without_echoing_key(monkeypatch, bad_key):
    monkeypatch.setattr(settings, "GRIEVANCE_ENCRYPTION_KEY", bad_key)

    with pytest.raises(GrievanceCryptoError) as error:
        GrievanceCipher.from_settings()

    assert not bad_key or bad_key not in str(error.value)


def test_cipher_rejects_low_diversity_placeholder_key(monkeypatch):
    repeated_byte = secrets.token_bytes(1)
    weak_key = base64.urlsafe_b64encode(repeated_byte * 32).decode("ascii").rstrip("=")
    monkeypatch.setattr(settings, "GRIEVANCE_ENCRYPTION_KEY", weak_key)

    with pytest.raises(GrievanceCryptoError):
        GrievanceCipher.from_settings()


def test_grievance_create_fails_closed_before_repository_access_without_key(monkeypatch):
    monkeypatch.setattr(settings, "GRIEVANCE_ENCRYPTION_KEY", None)
    repository = FakeGrievanceRepository()
    service = GrievanceService(repository)

    with pytest.raises(HTTPException) as error:
        service.create(_payload(), uuid4())

    assert error.value.status_code == 503
    assert "encryption" not in str(error.value.detail).lower()
    assert repository.item is None


@pytest.mark.parametrize("operation", ["read_contact", "read_content"])
def test_protected_reads_fail_closed_without_key(monkeypatch, operation):
    monkeypatch.setattr(settings, "GRIEVANCE_ENCRYPTION_KEY", None)
    service = GrievanceService(repository=None)
    item = SimpleNamespace(contact_encrypted=b"", content_encrypted=b"", resolution_encrypted=None)

    with pytest.raises(HTTPException) as error:
        getattr(service, operation)(item)

    assert error.value.status_code == 503
    assert "key" not in str(error.value.detail).lower()


def test_protected_read_with_wrong_configured_key_returns_generic_503(monkeypatch):
    first_key = _test_key()
    monkeypatch.setattr(settings, "GRIEVANCE_ENCRYPTION_KEY", first_key)
    stored = GrievanceCipher.from_settings().encrypt_json(
        {"citizen_name": "Private Citizen", "citizen_mobile": "+919000011111", "citizen_email": None},
        "contact",
    )
    monkeypatch.setattr(settings, "GRIEVANCE_ENCRYPTION_KEY", _test_key())
    service = GrievanceService(repository=None)

    with pytest.raises(HTTPException) as error:
        service.read_contact(SimpleNamespace(contact_encrypted=stored))

    assert error.value.status_code == 503
    assert "Private Citizen" not in str(error.value.detail)
    assert "key" not in str(error.value.detail).lower()


def test_create_encrypts_contact_and_case_content_before_persistence(monkeypatch):
    key = _test_key()
    monkeypatch.setattr(settings, "GRIEVANCE_ENCRYPTION_KEY", key)
    repository = FakeGrievanceRepository()
    payload = _payload()

    item = GrievanceService(repository).create(payload, uuid4())

    assert item is repository.item
    assert payload.citizen_name.encode("utf-8") not in item.contact_encrypted
    assert payload.citizen_mobile.replace(" ", "").encode() not in item.contact_encrypted
    assert payload.description.encode("utf-8") not in item.content_encrypted
    assert GrievanceCipher.from_settings().decrypt_json(item.contact_encrypted, "contact")["citizen_name"] == payload.citizen_name


def test_workflow_requires_resolution_text_and_rejects_invalid_transition(monkeypatch):
    repository = FakeGrievanceRepository()
    repository.item = SimpleNamespace(
        id=uuid4(), status="submitted", resolution_encrypted=None,
        department_id=None, assigned_to_id=None, assigned_at=None,
        resolved_at=None, priority="normal",
    )
    service = GrievanceService(repository)

    with pytest.raises(HTTPException) as error:
        service.update(repository.item.id, GrievanceUpdate(status="closed"))
    assert error.value.status_code == 409

    repository.item.status = "in_progress"
    with pytest.raises(HTTPException) as error:
        service.update(repository.item.id, GrievanceUpdate(status="resolved"))
    assert error.value.status_code == 422


def test_resolution_is_encrypted_and_reopen_clears_previous_resolution(monkeypatch):
    monkeypatch.setattr(settings, "GRIEVANCE_ENCRYPTION_KEY", _test_key())
    repository = FakeGrievanceRepository()
    repository.item = SimpleNamespace(
        id=uuid4(), status="in_progress", resolution_encrypted=None,
        department_id=None, assigned_to_id=None, assigned_at=None,
        resolved_at=None, priority="normal",
    )
    service = GrievanceService(repository)
    summary = "पूर्ण केले"

    service.update(
        repository.item.id,
        GrievanceUpdate(status="resolved", resolution_summary=summary),
    )
    encrypted_resolution = repository.item.resolution_encrypted
    assert repository.item.status == "resolved"
    assert summary.encode("utf-8") not in encrypted_resolution

    service.update(repository.item.id, GrievanceUpdate(status="in_progress"))
    assert repository.item.status == "in_progress"
    assert repository.item.resolution_encrypted is None
    assert repository.item.resolved_at is None
