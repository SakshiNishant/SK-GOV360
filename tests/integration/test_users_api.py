from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.core import dependencies as auth_dependencies
from app.core import permissions as permission_dependencies
from app.api.routes import users as user_routes
from app.db.session import get_db


class FakeResult:
    def scalars(self):
        return self

    def all(self):
        return []


class FakeDB:
    def __init__(self, objects=None):
        self.objects = objects or {}

    def execute(self, statement):
        return FakeResult()

    def get(self, model, object_id):
        return self.objects.get(object_id)


def make_test_user():
    return SimpleNamespace(
        id=uuid4(),
        full_name="Test Manager",
        username="test_manager",
        is_super_admin=False,
        is_active=True,
    )


def setup_test_client(user, fake_db, monkeypatch, is_super_admin=False):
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

    return TestClient(app)


def test_users_api_returns_200_with_permission(monkeypatch):
    user = make_test_user()

    monkeypatch.setattr(
        permission_dependencies,
        "user_is_super_admin",
        lambda db, user_id: False,
    )

    monkeypatch.setattr(
        permission_dependencies,
        "user_has_permission",
        lambda db, user_id, code: code == "users.view",
    )

    app.dependency_overrides[
        auth_dependencies.get_current_user
    ] = lambda: user

    app.dependency_overrides[get_db] = lambda: FakeDB()

    try:
        client = TestClient(app)
        response = client.get("/api/v1/users/")

        assert response.status_code == 200
        assert response.json() == []

    finally:
        app.dependency_overrides.clear()


def test_users_api_returns_403_without_permission(monkeypatch):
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
        response = client.get("/api/v1/users/")

        assert response.status_code == 403

    finally:
        app.dependency_overrides.clear()


def test_users_api_returns_401_without_authentication():
    client = TestClient(app)
    response = client.get("/api/v1/users/")

    assert response.status_code == 401


def test_non_super_admin_cannot_create_user_even_with_permission(
    monkeypatch,
):
    user = make_test_user()
    fake_db = FakeDB()

    monkeypatch.setattr(
        user_routes,
        "user_is_super_admin",
        lambda db, user_id: False,
    )

    try:
        client = setup_test_client(
            user,
            fake_db,
            monkeypatch,
            is_super_admin=False,
        )

        response = client.post(
            "/api/v1/users/",
            json={
                "full_name": "New Test User",
                "username": "new_test_user",
                "email": None,
                "mobile": None,
                "password": "A-Strong-Test-Password-123",
                "role_id": 8,
            },
        )

        assert response.status_code == 403
        assert response.json()["detail"] == (
            "Only Super Admin can create users"
        )

    finally:
        app.dependency_overrides.clear()


def test_super_admin_role_cannot_be_assigned_through_normal_api(
    monkeypatch,
):
    user = make_test_user()

    role = SimpleNamespace(
        id=1,
        name="Super Admin",
    )

    fake_db = FakeDB({
        1: role,
    })

    monkeypatch.setattr(
        user_routes,
        "user_is_super_admin",
        lambda db, user_id: True,
    )

    try:
        client = setup_test_client(
            user,
            fake_db,
            monkeypatch,
            is_super_admin=True,
        )

        response = client.post(
            "/api/v1/users/",
            json={
                "full_name": "New Super Admin",
                "username": "new_super_admin",
                "email": None,
                "mobile": None,
                "password": "A-Strong-Test-Password-123",
                "role_id": 1,
            },
        )

        assert response.status_code == 403
        assert response.json()["detail"] == (
            "Super Admin role cannot be assigned through this API"
        )

    finally:
        app.dependency_overrides.clear()


def test_super_admin_role_account_cannot_be_deactivated(
    monkeypatch,
):
    actor = make_test_user()

    target_id = uuid4()

    target_user = SimpleNamespace(
        id=target_id,
        full_name="Protected Administrator",
        username="protected_admin",
        is_super_admin=False,
        is_active=True,
    )

    fake_db = FakeDB({
        target_id: target_user,
    })

    monkeypatch.setattr(
        user_routes,
        "user_is_super_admin",
        lambda db, user_id: user_id == target_id,
    )

    try:
        client = setup_test_client(
            actor,
            fake_db,
            monkeypatch,
            is_super_admin=True,
        )

        response = client.patch(
            f"/api/v1/users/{target_id}/status",
            json={
                "is_active": False,
            },
        )

        assert response.status_code == 403
        assert response.json()["detail"] == (
            "Super Admin account cannot be deactivated through this API"
        )

        assert target_user.is_active is True

    finally:
        app.dependency_overrides.clear()
