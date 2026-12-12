from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.core import permissions as permission_dependencies
from app.core import dependencies as auth_dependencies
from app.core.permission_policy import (
    SENSITIVE_PERMISSION_CODES,
    super_admin_assignable_permission_codes,
)
from app.models import User


class FakeResult:
    def __init__(self, value=None, first_value=None):
        self.value = value
        self.first_value = first_value

    def scalar(self):
        return self.value

    def first(self):
        return self.first_value

    def scalar_one_or_none(self):
        return self.value


class FakeDB:
    def __init__(self, results):
        self.results = iter(results)

    def execute(self, statement):
        return next(self.results)


def test_super_admin_bypasses_permission_check(monkeypatch):
    user = SimpleNamespace(id=uuid4())
    db = object()

    monkeypatch.setattr(
        permission_dependencies,
        "user_is_super_admin",
        lambda db, user_id: True,
    )

    def permission_check_must_not_run(*args):
        pytest.fail("Permission lookup should be bypassed for Super Admin")

    monkeypatch.setattr(
        permission_dependencies,
        "user_has_permission",
        permission_check_must_not_run,
    )

    checker = permission_dependencies.require_permission(
        "users.manage"
    )

    result = checker(current_user=user, db=db)

    assert result is user


@pytest.mark.parametrize("permission_code", sorted(SENSITIVE_PERMISSION_CODES))
def test_super_admin_requires_explicit_sensitive_permission(monkeypatch, permission_code):
    user = SimpleNamespace(id=uuid4(), is_super_admin=True)
    db = object()
    checked = []

    monkeypatch.setattr(
        permission_dependencies,
        "user_is_super_admin",
        lambda db, user_id: True,
    )
    monkeypatch.setattr(
        permission_dependencies,
        "user_has_permission",
        lambda db, user_id, code: checked.append(code) or False,
    )

    checker = permission_dependencies.require_permission(permission_code)

    with pytest.raises(HTTPException) as exc:
        checker(current_user=user, db=db)

    assert exc.value.status_code == 403
    assert checked == [permission_code]


@pytest.mark.parametrize("permission_code", sorted(SENSITIVE_PERMISSION_CODES))
def test_super_admin_with_explicit_sensitive_permission_is_allowed(monkeypatch, permission_code):
    user = SimpleNamespace(id=uuid4())
    db = object()

    monkeypatch.setattr(
        permission_dependencies,
        "user_is_super_admin",
        lambda db, user_id: True,
    )
    monkeypatch.setattr(
        permission_dependencies,
        "user_has_permission",
        lambda db, user_id, code: code == permission_code,
    )

    checker = permission_dependencies.require_permission(permission_code)

    assert checker(current_user=user, db=db) is user


def test_is_super_admin_boolean_alone_does_not_grant_permission(monkeypatch):
    user = SimpleNamespace(id=uuid4(), is_super_admin=True)
    db = object()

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

    checker = permission_dependencies.require_permission("grievances.contact.view")

    with pytest.raises(HTTPException) as exc:
        checker(current_user=user, db=db)

    assert exc.value.status_code == 403


def test_super_admin_seed_policy_excludes_sensitive_permissions():
    assigned_codes = super_admin_assignable_permission_codes(
        {
            "users.manage",
            "grievances.contact.view",
            "grievances.content.view",
        }
    )

    assert "users.manage" in assigned_codes
    assert not (assigned_codes & SENSITIVE_PERMISSION_CODES)


def test_user_with_permission_is_allowed(monkeypatch):
    user = SimpleNamespace(id=uuid4())
    db = object()

    monkeypatch.setattr(
        permission_dependencies,
        "user_is_super_admin",
        lambda db, user_id: False,
    )

    monkeypatch.setattr(
        permission_dependencies,
        "user_has_permission",
        lambda db, user_id, code: code == "reports.view",
    )

    checker = permission_dependencies.require_permission(
        "reports.view"
    )

    assert checker(current_user=user, db=db) is user


def test_user_without_permission_gets_403(monkeypatch):
    user = SimpleNamespace(id=uuid4())
    db = object()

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

    checker = permission_dependencies.require_permission(
        "access_scopes.manage"
    )

    with pytest.raises(HTTPException) as exc:
        checker(current_user=user, db=db)

    assert exc.value.status_code == 403


def test_user_has_permission_returns_true():
    db = FakeDB([FakeResult(value=True)])

    result = permission_dependencies.user_has_permission(
        db,
        uuid4(),
        "reports.view",
    )

    assert result is True


def test_user_has_permission_returns_false():
    db = FakeDB([FakeResult(value=False)])

    result = permission_dependencies.user_has_permission(
        db,
        uuid4(),
        "users.delete",
    )

    assert result is False


def test_scope_administration_requires_its_explicit_permission(monkeypatch):
    user = SimpleNamespace(id=uuid4())
    db = object()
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

    checker = permission_dependencies.require_permission("access_scopes.manage")
    with pytest.raises(HTTPException) as exc:
        checker(current_user=user, db=db)
    assert exc.value.status_code == 403


def test_super_admin_role_is_detected():
    db = FakeDB([FakeResult(first_value=(1,))])

    result = permission_dependencies.user_is_super_admin(
        db,
        uuid4(),
    )

    assert result is True


def test_non_super_admin_role_is_not_detected():
    db = FakeDB([FakeResult(first_value=None)])

    result = permission_dependencies.user_is_super_admin(
        db,
        uuid4(),
    )

    assert result is False


def test_revoked_token_is_rejected(monkeypatch):
    user_id = uuid4()

    monkeypatch.setattr(
        auth_dependencies,
        "decode_access_token",
        lambda token: {
            "sub": str(user_id),
            "jti": "revoked-test-jti",
        },
    )

    credentials = SimpleNamespace(
        credentials="fake-test-token"
    )

    db = FakeDB([FakeResult(value=1)])

    with pytest.raises(HTTPException) as exc:
        auth_dependencies.get_current_user(
            credentials=credentials,
            db=db,
        )

    assert exc.value.status_code == 401


def test_inactive_user_is_rejected(monkeypatch):
    user_id = uuid4()

    monkeypatch.setattr(
        auth_dependencies,
        "decode_access_token",
        lambda token: {
            "sub": str(user_id),
            "jti": "inactive-user-test-jti",
        },
    )

    credentials = SimpleNamespace(
        credentials="fake-test-token"
    )

    inactive_user = SimpleNamespace(
        id=user_id,
        is_active=False,
    )

    db = FakeDB([
        FakeResult(value=None),
        FakeResult(value=inactive_user),
    ])

    with pytest.raises(HTTPException) as exc:
        auth_dependencies.get_current_user(
            credentials=credentials,
            db=db,
        )

    assert exc.value.status_code == 401
