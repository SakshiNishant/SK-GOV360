from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.main import app
from app.core import dependencies as auth_dependencies
from app.core import permissions as permission_dependencies


def make_test_user():
    return SimpleNamespace(
        id=uuid4(),
        full_name="Test User",
        username="test_user",
        is_super_admin=False,
    )


def test_dashboard_returns_200_with_permission(monkeypatch):
    user = make_test_user()

    app.dependency_overrides[
        auth_dependencies.get_current_user
    ] = lambda: user

    monkeypatch.setattr(
        permission_dependencies,
        "user_is_super_admin",
        lambda db, user_id: False,
    )

    monkeypatch.setattr(
        permission_dependencies,
        "user_has_permission",
        lambda db, user_id, code: True,
    )

    try:
        client = TestClient(app)
        response = client.get("/api/v1/dashboard/me")

        assert response.status_code == 200
        assert response.json()["user"]["username"] == "test_user"

    finally:
        app.dependency_overrides.clear()


def test_dashboard_returns_403_without_permission(monkeypatch):
    user = make_test_user()

    app.dependency_overrides[
        auth_dependencies.get_current_user
    ] = lambda: user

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
        response = client.get("/api/v1/dashboard/me")

        assert response.status_code == 403

    finally:
        app.dependency_overrides.clear()


def test_dashboard_returns_401_without_authentication():
    client = TestClient(app)

    response = client.get("/api/v1/dashboard/me")

    assert response.status_code == 401
