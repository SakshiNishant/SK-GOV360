from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.routes import grievances as grievance_routes
from app.core import dependencies as auth_dependencies
from app.core import permissions as permission_dependencies
from app.core.config import settings
from app.core.access_scope import GeographyLevel, GeographyScope, ScopeGrant
from app.core.scope_authorization import get_scope_resolver
from app.db.session import get_db
from app.main import app


class FakeDB:
    def __init__(self):
        self.committed = False
        self.rolled_back = False

    def flush(self):
        pass

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


TEST_CONSTITUENCY_ID = uuid4()


class FakeScopeResolver:
    def resolve(self, user_id):
        return (ScopeGrant(
            geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(TEST_CONSTITUENCY_ID)),
        ),)

    def is_record_assigned(self, user_id, resource_type, record_id):
        return True


@pytest.fixture(autouse=True)
def clear_dependency_overrides():
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()


def _client(monkeypatch, permissions=()):
    user = SimpleNamespace(id=uuid4(), full_name="Test grievance user", username="grv_test")
    fake_db = FakeDB()
    app.dependency_overrides[auth_dependencies.get_current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: fake_db
    app.dependency_overrides[get_scope_resolver] = lambda: FakeScopeResolver()
    monkeypatch.setattr(permission_dependencies, "user_is_super_admin", lambda db, user_id: False)
    monkeypatch.setattr(
        permission_dependencies,
        "user_has_permission",
        lambda db, user_id, code: code in set(permissions),
    )
    return TestClient(app, raise_server_exceptions=False), user, fake_db


def _payload(**overrides):
    value = {
        "constituency_id": str(TEST_CONSTITUENCY_ID),
        "category": "water_supply",
        "citizen_name": "Citizen Name",
        "citizen_mobile": "+91 98765 43210",
        "subject": "Water issue",
        "description": "Private complaint narrative",
    }
    value.update(overrides)
    return value


def _metadata_item():
    return SimpleNamespace(
        id=uuid4(),
        reference_code="GRV-20261130-ABCD1234EFGH5678",
        constituency_id=TEST_CONSTITUENCY_ID,
        area_id=None,
        department_id=None,
        assigned_to_id=None,
        created_by_id=uuid4(),
        category="water_supply",
        priority="normal",
        status="submitted",
        language="mr",
        channel="office",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
        assigned_at=None,
        resolved_at=None,
        contact_encrypted=b"ciphertext-only",
        content_encrypted=b"ciphertext-only",
        citizen_name="DO NOT SERIALIZE",
    )


def test_application_health_does_not_require_grievance_key(monkeypatch):
    monkeypatch.setattr(settings, "GRIEVANCE_ENCRYPTION_KEY", None)
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200


@pytest.mark.parametrize("key", [None, "not-a-valid-key"])
def test_create_returns_controlled_503_without_valid_key(monkeypatch, key):
    monkeypatch.setattr(settings, "GRIEVANCE_ENCRYPTION_KEY", key)
    client, _, _ = _client(monkeypatch, {"grievances.manage"})

    response = client.post("/api/v1/grievances", json=_payload())

    assert response.status_code == 503
    assert "citizen" not in response.text.lower()
    assert "+91 98765 43210" not in response.text
    assert "not-a-valid-key" not in response.text


def test_grievance_validation_errors_do_not_echo_contact_or_narrative(monkeypatch):
    client, _, _ = _client(monkeypatch, {"grievances.manage"})
    private_value = "private-555-secret"
    payload = _payload(citizen_mobile=private_value, description="Unique private narrative")

    response = client.post("/api/v1/grievances", json=payload)

    assert response.status_code == 422
    assert private_value not in response.text
    assert "Unique private narrative" not in response.text


def test_metadata_contract_excludes_ciphertext_and_citizen_fields(monkeypatch):
    item = _metadata_item()
    service = SimpleNamespace(get=lambda grievance_id: item)
    client, _, _ = _client(monkeypatch, {"grievances.view"})
    app.dependency_overrides[grievance_routes.get_service] = lambda: service

    response = client.get(f"/api/v1/grievances/{item.id}")

    assert response.status_code == 200
    assert "contact_encrypted" not in response.text
    assert "content_encrypted" not in response.text
    assert "DO NOT SERIALIZE" not in response.text
    assert "citizen_name" not in response.text


def test_create_audit_excludes_contact_and_narrative(monkeypatch):
    item = _metadata_item()
    client, _, fake_db = _client(monkeypatch, {"grievances.manage"})
    service = SimpleNamespace(create=lambda payload, creator_id: item)
    app.dependency_overrides[grievance_routes.get_service] = lambda: service
    audit_events = []
    monkeypatch.setattr(grievance_routes, "create_audit_log", lambda **values: audit_events.append(values))

    response = client.post("/api/v1/grievances", json=_payload())

    assert response.status_code == 201
    assert fake_db.committed
    assert len(audit_events) == 1
    serialized_audit = repr(audit_events[0])
    assert "Citizen Name" not in serialized_audit
    assert "+91 98765 43210" not in serialized_audit
    assert "Private complaint narrative" not in serialized_audit


def test_authorized_content_read_is_audited_without_protected_values(monkeypatch):
    item = _metadata_item()
    content = {
        "subject": "Private subject",
        "description": "Private narrative",
        "resolution_summary": None,
    }
    service = SimpleNamespace(get=lambda grievance_id: item, read_content=lambda record: content)
    client, _, fake_db = _client(
        monkeypatch,
        {"grievances.view", "grievances.content.view"},
    )
    app.dependency_overrides[grievance_routes.get_service] = lambda: service
    audit_events = []
    monkeypatch.setattr(grievance_routes, "create_audit_log", lambda **values: audit_events.append(values))

    response = client.get(f"/api/v1/grievances/{item.id}/content")

    assert response.status_code == 200
    assert response.json() == content
    assert fake_db.committed
    assert len(audit_events) == 1
    audit = audit_events[0]
    assert audit["action"] == "GRIEVANCE_CONTENT_VIEWED"
    assert "Private subject" not in repr(audit)
    assert "Private narrative" not in repr(audit)


def test_contact_read_requires_both_view_and_contact_permissions(monkeypatch):
    item = _metadata_item()
    service = SimpleNamespace(
        get=lambda grievance_id: pytest.fail("Protected service must not run after denial"),
        read_contact=lambda item: pytest.fail("Protected service must not run after denial"),
    )
    client, _, _ = _client(monkeypatch, {"grievances.contact.view"})
    app.dependency_overrides[grievance_routes.get_service] = lambda: service

    response = client.get(f"/api/v1/grievances/{item.id}/contact")

    assert response.status_code == 403


def test_authorized_contact_read_is_audited_without_protected_values(monkeypatch):
    item = _metadata_item()
    contact = {
        "citizen_name": "Private Citizen",
        "citizen_mobile": "+91 90000 11111",
        "citizen_email": "private@example.test",
    }
    service = SimpleNamespace(get=lambda grievance_id: item, read_contact=lambda record: contact)
    client, _, fake_db = _client(
        monkeypatch,
        {"grievances.view", "grievances.contact.view"},
    )
    app.dependency_overrides[grievance_routes.get_service] = lambda: service
    audit_events = []
    monkeypatch.setattr(grievance_routes, "create_audit_log", lambda **values: audit_events.append(values))

    response = client.get(f"/api/v1/grievances/{item.id}/contact")

    assert response.status_code == 200
    assert response.json() == contact
    assert fake_db.committed
    assert len(audit_events) == 1
    audit = audit_events[0]
    assert audit["action"] == "GRIEVANCE_CONTACT_VIEWED"
    assert "before_data" not in audit
    assert "after_data" not in audit
    assert "+91 90000 11111" not in repr(audit)
    assert "Private Citizen" not in repr(audit)


@pytest.mark.parametrize("endpoint", ["contact", "content"])
@pytest.mark.parametrize("key", [None, "not-a-valid-key"])
def test_protected_reads_return_redacted_503_without_valid_key(monkeypatch, endpoint, key):
    from app.services.grievance import GrievanceService

    monkeypatch.setattr(settings, "GRIEVANCE_ENCRYPTION_KEY", key)
    item = _metadata_item()
    service_impl = GrievanceService(repository=None)
    service = SimpleNamespace(
        get=lambda grievance_id: item,
        read_contact=service_impl.read_contact,
        read_content=service_impl.read_content,
    )
    client, _, fake_db = _client(
        monkeypatch,
        {"grievances.view", "grievances.contact.view", "grievances.content.view"},
    )
    app.dependency_overrides[grievance_routes.get_service] = lambda: service

    response = client.get(f"/api/v1/grievances/{item.id}/{endpoint}")

    assert response.status_code == 503
    assert "Private" not in response.text
    assert "not-a-valid-key" not in response.text
    assert fake_db.rolled_back
