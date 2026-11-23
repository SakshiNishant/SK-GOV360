from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.main import app
from app.core import dependencies as auth_dependencies
from app.core import permissions as permission_dependencies
from app.api.routes import dashboard as dashboard_routes
from app.db.session import get_db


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


def test_dashboard_uses_role_membership_not_boolean_flag_for_super_admin(
    monkeypatch,
):
    # Boolean True ?????? Role Membership False ???? ?? Dashboard False ??????.
    user = make_test_user()
    user.is_super_admin = True

    app.dependency_overrides[
        auth_dependencies.get_current_user
    ] = lambda: user
    app.dependency_overrides[get_db] = lambda: object()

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
    monkeypatch.setattr(
        dashboard_routes,
        "user_is_super_admin",
        lambda db, user_id: False,
    )

    try:
        client = TestClient(app)
        response = client.get("/api/v1/dashboard/me")

        assert response.status_code == 200
        assert response.json()["user"]["is_super_admin"] is False

    finally:
        app.dependency_overrides.clear()


def test_dashboard_identifies_super_admin_from_role_membership(
    monkeypatch,
):
    # Boolean False ?????? Role Membership True ???? ?? Dashboard True ??????.
    user = make_test_user()
    user.is_super_admin = False

    app.dependency_overrides[
        auth_dependencies.get_current_user
    ] = lambda: user
    app.dependency_overrides[get_db] = lambda: object()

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
    monkeypatch.setattr(
        dashboard_routes,
        "user_is_super_admin",
        lambda db, user_id: True,
    )

    try:
        client = TestClient(app)
        response = client.get("/api/v1/dashboard/me")

        assert response.status_code == 200
        assert response.json()["user"]["is_super_admin"] is True

    finally:
        app.dependency_overrides.clear()
