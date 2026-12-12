from uuid import uuid4

from sqlalchemy import select

from app import main
from app.core.access_scope import GeographyLevel, GeographyScope, ScopeGrant
from app.core.config import settings
from app.core.dependencies import get_current_user
from app.models import Permission, Role, RolePermission, User, UserRole


class FakeScopeResolver:
    def __init__(self, grants):
        self.grants = tuple(grants)

    def resolve(self, user_id):
        return self.grants

    def is_super_admin(self, user_id):
        return False


def test_persistent_scope_route_injection_enforces_exact_geography(
    postgres_client,
    postgres_context,
    monkeypatch,
):
    db = postgres_context["db"]
    admin = postgres_context["admin_user"]
    suffix = uuid4().hex[:16].upper()

    constituency_response = postgres_client.post(
        "/api/v1/constituencies",
        json={
            "name": "PostgreSQL Scoped Issue Constituency",
            "code": f"SR{suffix}",
            "district": "Nashik",
            "state": "Maharashtra",
        },
    )
    assert constituency_response.status_code == 201, constituency_response.text
    constituency_id = constituency_response.json()["id"]

    issue_response = postgres_client.post(
        "/api/v1/issues",
        json={
            "title": "Scoped route enforcement test issue",
            "constituency_id": constituency_id,
            "classification": "internal",
        },
    )
    assert issue_response.status_code == 201, issue_response.text
    issue_id = issue_response.json()["id"]

    role = Role(
        name=f"PostgreSQL Scoped Issue Role {suffix}",
        description="Test-only role for exact geography enforcement",
        is_system_role=False,
    )
    scoped_user = User(
        full_name="PostgreSQL Scoped Issue User",
        username=f"pg_scoped_issue_{uuid4().hex}",
        password_hash="not-a-real-password-hash",
        is_active=True,
        is_super_admin=False,
    )
    permission = db.scalar(
        select(Permission).where(Permission.code == "issues.view")
    )
    if permission is None:
        permission = Permission(
            code="issues.view",
            description="View issue records for scope acceptance tests",
        )
        db.add(permission)
        db.flush()

    db.add_all([role, scoped_user])
    db.flush()
    db.add_all([
        UserRole(user_id=scoped_user.id, role_id=role.id),
        RolePermission(role_id=role.id, permission_id=permission.id),
    ])
    db.commit()

    resolver = FakeScopeResolver([
        ScopeGrant(
            geography=GeographyScope(
                GeographyLevel.CONSTITUENCY,
                str(constituency_id),
            )
        )
    ])
    previous_resolver = getattr(main.app.state, "scope_grant_resolver", None)
    monkeypatch.setattr(settings, "SCOPE_ASSIGNMENTS_ENABLED", True)
    main.app.state.scope_grant_resolver = resolver
    main.app.dependency_overrides[get_current_user] = lambda: scoped_user

    try:
        allowed = postgres_client.get(f"/api/v1/issues/{issue_id}")
        assert allowed.status_code == 200, allowed.text

        resolver.grants = (
            ScopeGrant(
                geography=GeographyScope(
                    GeographyLevel.CONSTITUENCY,
                    str(uuid4()),
                )
            ),
        )
        wrong_constituency = postgres_client.get(f"/api/v1/issues/{issue_id}")
        assert wrong_constituency.status_code == 403

        resolver.grants = (
            ScopeGrant(
                geography=GeographyScope(
                    GeographyLevel.DISTRICT,
                    "Nashik",
                )
            ),
        )
        parent_level_only = postgres_client.get(f"/api/v1/issues/{issue_id}")
        assert parent_level_only.status_code == 403
    finally:
        main.app.dependency_overrides[get_current_user] = lambda: admin
        if previous_resolver is None:
            if hasattr(main.app.state, "scope_grant_resolver"):
                delattr(main.app.state, "scope_grant_resolver")
        else:
            main.app.state.scope_grant_resolver = previous_resolver
