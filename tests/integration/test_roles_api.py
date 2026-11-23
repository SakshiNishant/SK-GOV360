
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core import dependencies as auth_dependencies
from app.core import permissions as permission_dependencies
from app.api.routes import roles as role_routes
from app.db.session import get_db
from app.models import Permission, Role, RolePermission


class FakeResult:
    def __init__(self, items=None):
        self.items = items or []

    def scalars(self):
        return self

    def all(self):
        return self.items


class FakeDB:
    def __init__(self, objects=None, results=None):
        self.objects = objects or {}
        self.results = list(results or [])
        self.added = []
        self.deleted = []
        self.committed = False
        self.rolled_back = False

    def execute(self, statement):
        if self.results:
            return FakeResult(self.results.pop(0))
        return FakeResult()

    def get(self, model, object_id):
        return self.objects.get(object_id)

    def add(self, obj):
        self.added.append(obj)

        if isinstance(obj, Role) and obj.id is None:
            obj.id = 100
            obj.created_at = datetime.now(timezone.utc)

    def delete(self, obj):
        self.deleted.append(obj)

    def flush(self):
        pass

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def refresh(self, obj):
        pass


@pytest.fixture(autouse=True)
def clear_dependency_overrides():
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()


def make_test_user():
    return SimpleNamespace(
        id=uuid4(),
        full_name="Test Administrator",
        username="test_admin",
        is_super_admin=False,
        is_active=True,
    )


def setup_test_client(user, fake_db, monkeypatch, is_super_admin=True):
    app.dependency_overrides[
        auth_dependencies.get_current_user
    ] = lambda: user

    app.dependency_overrides[get_db] = lambda: fake_db

    monkeypatch.setattr(
        permission_dependencies,
        "user_is_super_admin",
        lambda db, user_id: is_super_admin,
    )

    monkeypatch.setattr(
        permission_dependencies,
        "user_has_permission",
        lambda db, user_id, code: True,
    )

    monkeypatch.setattr(
        role_routes,
        "user_is_super_admin",
        lambda db, user_id: is_super_admin,
    )

    return TestClient(app)


def make_role(role_id=10, name="Research Team", is_system_role=False):
    role = Role(
        name=name,
        description="Test role",
        is_system_role=is_system_role,
    )
    role.id = role_id
    role.created_at = datetime.now(timezone.utc)
    return role


# ---------------------------------------------------------
# LIST ROLES
# ---------------------------------------------------------

def test_roles_api_returns_200_with_permission(monkeypatch):
    user = make_test_user()
    fake_db = FakeDB()

    client = setup_test_client(
        user,
        fake_db,
        monkeypatch,
        is_super_admin=True,
    )

    response = client.get("/api/v1/roles/")

    assert response.status_code == 200
    assert response.json() == []


def test_roles_api_returns_403_without_permission(monkeypatch):
    user = make_test_user()
    fake_db = FakeDB()

    monkeypatch.setattr(
        permission_dependencies,
        "user_is_super_admin",
        lambda db, user_id: False,
    )

    monkeypatch.setattr(
        permission_dependencies,
        "user_has_permission",
        lambda db, user_id, code: False,
    )

    app.dependency_overrides[
        auth_dependencies.get_current_user
    ] = lambda: user

    app.dependency_overrides[get_db] = lambda: fake_db

    client = TestClient(app)

    response = client.get("/api/v1/roles/")

    assert response.status_code == 403


# ---------------------------------------------------------
# CREATE ROLE
# ---------------------------------------------------------

def test_non_super_admin_cannot_create_role(monkeypatch):
    user = make_test_user()
    fake_db = FakeDB()

    client = setup_test_client(
        user,
        fake_db,
        monkeypatch,
        is_super_admin=False,
    )

    response = client.post(
        "/api/v1/roles/",
        json={
            "name": "New Research Role",
            "description": "Research access",
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "Only Super Admin can manage roles and permissions"
    )
    assert fake_db.added == []
    assert fake_db.committed is False


def test_super_admin_role_cannot_be_created(monkeypatch):
    user = make_test_user()
    fake_db = FakeDB()

    client = setup_test_client(
        user,
        fake_db,
        monkeypatch,
        is_super_admin=True,
    )

    response = client.post(
        "/api/v1/roles/",
        json={
            "name": "Super Admin",
            "description": "Protected role",
        },
    )

    assert response.status_code == 403
    assert fake_db.added == []


def test_create_role_success_and_audit_log(monkeypatch):
    user = make_test_user()
    fake_db = FakeDB()
    audit_calls = []

    monkeypatch.setattr(
        role_routes,
        "create_audit_log",
        lambda **kwargs: audit_calls.append(kwargs),
    )

    client = setup_test_client(
        user,
        fake_db,
        monkeypatch,
        is_super_admin=True,
    )

    response = client.post(
        "/api/v1/roles/",
        json={
            "name": "New Research Role",
            "description": "Research access",
        },
    )

    assert response.status_code == 201
    assert response.json()["name"] == "New Research Role"
    assert response.json()["is_system_role"] is False

    assert fake_db.committed is True
    assert len(audit_calls) == 1
    assert audit_calls[0]["action"] == "CREATE_ROLE"
    assert audit_calls[0]["module"] == "ROLE_MANAGEMENT"


# ---------------------------------------------------------
# UPDATE ROLE
# ---------------------------------------------------------

def test_super_admin_role_cannot_be_updated(monkeypatch):
    user = make_test_user()
    protected_role = make_role(
        role_id=1,
        name="Super Admin",
        is_system_role=True,
    )

    fake_db = FakeDB(objects={1: protected_role})

    client = setup_test_client(
        user,
        fake_db,
        monkeypatch,
        is_super_admin=True,
    )

    response = client.patch(
        "/api/v1/roles/1",
        json={"description": "Changed description"},
    )

    assert response.status_code == 403
    assert protected_role.description == "Test role"
    assert fake_db.committed is False


def test_system_role_name_cannot_be_changed(monkeypatch):
    user = make_test_user()
    system_role = make_role(
        role_id=2,
        name="Research Team",
        is_system_role=True,
    )

    fake_db = FakeDB(objects={2: system_role})

    client = setup_test_client(
        user,
        fake_db,
        monkeypatch,
        is_super_admin=True,
    )

    response = client.patch(
        "/api/v1/roles/2",
        json={"name": "Changed System Role"},
    )

    assert response.status_code == 403
    assert system_role.name == "Research Team"
    assert fake_db.committed is False


def test_update_role_success_and_audit_log(monkeypatch):
    user = make_test_user()
    role = make_role()

    fake_db = FakeDB(objects={10: role})
    audit_calls = []

    monkeypatch.setattr(
        role_routes,
        "create_audit_log",
        lambda **kwargs: audit_calls.append(kwargs),
    )

    client = setup_test_client(
        user,
        fake_db,
        monkeypatch,
        is_super_admin=True,
    )

    response = client.patch(
        "/api/v1/roles/10",
        json={"description": "Updated description"},
    )

    assert response.status_code == 200
    assert response.json()["description"] == "Updated description"

    assert fake_db.committed is True
    assert len(audit_calls) == 1
    assert audit_calls[0]["action"] == "UPDATE_ROLE"
    assert audit_calls[0]["before_data"]["description"] == "Test role"
    assert audit_calls[0]["after_data"]["description"] == (
        "Updated description"
    )


# ---------------------------------------------------------
# ROLE PERMISSIONS
# ---------------------------------------------------------

def test_super_admin_permissions_cannot_be_modified(monkeypatch):
    user = make_test_user()

    protected_role = make_role(
        role_id=1,
        name="Super Admin",
        is_system_role=True,
    )

    fake_db = FakeDB(objects={1: protected_role})

    client = setup_test_client(
        user,
        fake_db,
        monkeypatch,
        is_super_admin=True,
    )

    response = client.put(
        "/api/v1/roles/1/permissions",
        json={"permission_ids": []},
    )

    assert response.status_code == 403
    assert fake_db.committed is False


def test_invalid_permission_ids_are_rejected(monkeypatch):
    user = make_test_user()
    role = make_role()

    fake_db = FakeDB(
        objects={10: role},
        results=[[]],
    )

    client = setup_test_client(
        user,
        fake_db,
        monkeypatch,
        is_super_admin=True,
    )

    response = client.put(
        "/api/v1/roles/10/permissions",
        json={"permission_ids": [99999]},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "One or more permission IDs are invalid"
    )
    assert fake_db.committed is False


def test_duplicate_permission_ids_are_rejected(monkeypatch):
    user = make_test_user()
    fake_db = FakeDB()

    client = setup_test_client(
        user,
        fake_db,
        monkeypatch,
        is_super_admin=True,
    )

    response = client.put(
        "/api/v1/roles/10/permissions",
        json={"permission_ids": [1, 1]},
    )

    assert response.status_code == 422


def test_assign_permission_success_and_audit_log(monkeypatch):
    user = make_test_user()
    role = make_role()

    permission = Permission(
        id=1,
        code="dashboard.view",
        description="View dashboard",
    )

    fake_db = FakeDB(
        objects={10: role},
        results=[
            [permission],
            [],
            [],
        ],
    )

    audit_calls = []

    monkeypatch.setattr(
        role_routes,
        "create_audit_log",
        lambda **kwargs: audit_calls.append(kwargs),
    )

    client = setup_test_client(
        user,
        fake_db,
        monkeypatch,
        is_super_admin=True,
    )

    response = client.put(
        "/api/v1/roles/10/permissions",
        json={"permission_ids": [1]},
    )

    assert response.status_code == 200
    assert response.json()["role_id"] == 10
    assert len(response.json()["permissions"]) == 1
    assert response.json()["permissions"][0]["code"] == "dashboard.view"

    assert fake_db.committed is True
    assert len(audit_calls) == 1
    assert audit_calls[0]["action"] == "UPDATE_ROLE_PERMISSIONS"
    assert audit_calls[0]["before_data"]["permission_codes"] == []
    assert audit_calls[0]["after_data"]["permission_codes"] == [
        "dashboard.view"
    ]


def test_permission_update_without_changes_does_not_create_audit(
    monkeypatch,
):
    user = make_test_user()
    role = make_role()

    permission = Permission(
        id=1,
        code="dashboard.view",
        description="View dashboard",
    )

    fake_db = FakeDB(
        objects={10: role},
        results=[
            [permission],
            [],
            ["dashboard.view"],
        ],
    )

    audit_calls = []

    monkeypatch.setattr(
        role_routes,
        "create_audit_log",
        lambda **kwargs: audit_calls.append(kwargs),
    )

    client = setup_test_client(
        user,
        fake_db,
        monkeypatch,
        is_super_admin=True,
    )

    response = client.put(
        "/api/v1/roles/10/permissions",
        json={"permission_ids": [1]},
    )

    assert response.status_code == 200
    assert fake_db.committed is False
    assert audit_calls == []

def test_revoke_all_permissions_success_and_audit_log(monkeypatch):
    user = make_test_user()
    role = make_role()

    existing_permission = RolePermission(
        role_id=10,
        permission_id=1,
    )

    fake_db = FakeDB(
        objects={10: role},
        results=[
            [existing_permission],
            ["dashboard.view"],
        ],
    )

    audit_calls = []

    monkeypatch.setattr(
        role_routes,
        "create_audit_log",
        lambda **kwargs: audit_calls.append(kwargs),
    )

    client = setup_test_client(
        user,
        fake_db,
        monkeypatch,
        is_super_admin=True,
    )

    response = client.put(
        "/api/v1/roles/10/permissions",
        json={"permission_ids": []},
    )

    assert response.status_code == 200
    assert response.json()["permissions"] == []

    assert len(fake_db.deleted) == 1
    assert fake_db.committed is True

    assert len(audit_calls) == 1
    assert audit_calls[0]["action"] == "UPDATE_ROLE_PERMISSIONS"
    assert audit_calls[0]["before_data"]["permission_codes"] == [
        "dashboard.view"
    ]
    assert audit_calls[0]["after_data"]["permission_codes"] == []
