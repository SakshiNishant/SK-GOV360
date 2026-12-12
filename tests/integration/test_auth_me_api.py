import inspect
from types import SimpleNamespace
from uuid import uuid4

from app.api.routes import auth as auth_routes
from app.core import dependencies as auth_dependencies
from app.core.permission_policy import SENSITIVE_PERMISSION_CODES
from app.main import app


def make_test_user(*, is_super_admin_flag: bool = False):
    return SimpleNamespace(
        id=uuid4(),
        full_name="Test Officer",
        username="test_officer",
        email="officer@example.gov.in",
        mobile="+919876543210",
        is_active=True,
        is_super_admin=is_super_admin_flag,
    )


def test_auth_me_is_registered_in_openapi_and_requires_get_current_user():
    schema = app.openapi()
    assert "get" in schema["paths"]["/api/v1/auth/me"]
    sig = inspect.signature(auth_routes.get_authenticated_profile)
    assert sig.parameters["current_user"].default.dependency is auth_dependencies.get_current_user


def test_auth_me_uses_role_membership_and_returns_effective_permissions(monkeypatch):
    user = make_test_user(is_super_admin_flag=True)

    monkeypatch.setattr(auth_routes, "user_is_super_admin", lambda db, user_id: False)
    monkeypatch.setattr(auth_routes, "get_user_role_names", lambda db, user_id: ["PA / Office Manager"])
    monkeypatch.setattr(
        auth_routes,
        "get_user_effective_permissions",
        lambda db, user_id, is_super_admin=None: ["dashboard.view", "office_tasks.view"],
    )

    body = auth_routes.get_authenticated_profile(current_user=user, db=object())
    assert body.system == "SK-GOV360"
    assert body.user.username == "test_officer"
    assert body.user.is_super_admin is False
    assert body.roles == ["PA / Office Manager"]
    assert body.permissions == ["dashboard.view", "office_tasks.view"]
    assert body.scope_assignments_enabled is False


def test_effective_permissions_keep_sensitive_grievance_codes_explicit():
    from app.services import permissions as permission_service

    class FakeScalarResult:
        def __init__(self, rows):
            self._rows = rows

        def scalars(self):
            return self

        def all(self):
            return list(self._rows)

    class FakePermDB:
        def __init__(self):
            self.calls = 0

        def execute(self, statement):
            self.calls += 1
            if self.calls == 1:
                return FakeScalarResult(["dashboard.view"])
            return FakeScalarResult(
                [
                    "dashboard.view",
                    "users.view",
                    "grievances.view",
                    "grievances.contact.view",
                    "grievances.content.view",
                ]
            )

    perms = permission_service.get_user_effective_permissions(
        FakePermDB(),
        uuid4(),
        is_super_admin=True,
    )
    assert "dashboard.view" in perms
    assert "users.view" in perms
    assert "grievances.view" in perms
    for sensitive_code in SENSITIVE_PERMISSION_CODES:
        assert sensitive_code not in perms
