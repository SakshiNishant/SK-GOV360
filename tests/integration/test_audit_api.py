from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.core import dependencies as auth_dependencies
from app.core import permissions as permission_dependencies
from app.db.session import get_db


class FakeResult:
    def scalar_one(self):
        return 0

    def all(self):
        return []


class FakeDB:
    def execute(self, statement):
        return FakeResult()


def make_test_user():
    return SimpleNamespace(
        id=uuid4(),
        full_name="Test Auditor",
        username="test_auditor",
        is_super_admin=False,
    )


def test_audit_api_returns_200_with_permission(monkeypatch):
    user = make_test_user()

    app.dependency_overrides[
        auth_dependencies.get_current_user
    ] = lambda: user

    app.dependency_overrides[get_db] = lambda: FakeDB()

    monkeypatch.setattr(
        permission_dependencies,
        "user_is_super_admin",
        lambda db, user_id: False,
    )

    monkeypatch.setattr(
        permission_dependencies,
        "user_has_permission",
        lambda db, user_id, code: code == "audit.view",
    )

    try:
        client = TestClient(app)
        response = client.get("/api/v1/audit/")

        assert response.status_code == 200
        assert response.json()["total"] == 0
        assert response.json()["items"] == []

    finally:
        app.dependency_overrides.clear()


def test_audit_api_returns_403_without_permission(monkeypatch):
    user = make_test_user()

    app.dependency_overrides[
        auth_dependencies.get_current_user
    ] = lambda: user

    app.dependency_overrides[get_db] = lambda: FakeDB()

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

    try:
        client = TestClient(app)
        response = client.get("/api/v1/audit/")

        assert response.status_code == 403

    finally:
        app.dependency_overrides.clear()


def test_audit_api_returns_401_without_authentication():
    client = TestClient(app)

    response = client.get("/api/v1/audit/")

    assert response.status_code == 401
