from uuid import uuid4

from sqlalchemy import select

from app import main
from app.core.access_scope import GeographyLevel, GeographyScope, ScopeGrant
from app.core.config import settings
from app.core.dependencies import get_current_user
from app.models import Document, Permission, Role, RolePermission, User, UserRole
from app.models import DevelopmentWorkDocument


class FakeDevelopmentScopeResolver:
    def __init__(self, grants):
        self.grants = tuple(grants)

    def resolve(self, user_id):
        return self.grants

    def is_super_admin(self, user_id):
        return False


def test_development_work_document_links_enforce_both_resource_scopes(
    postgres_client,
    postgres_context,
    monkeypatch,
):
    db = postgres_context["db"]
    admin = postgres_context["admin_user"]
    suffix = uuid4().hex[:14].upper()

    first_constituency_response = postgres_client.post(
        "/api/v1/constituencies",
        json={
            "name": "Development Work Document Scope A",
            "code": f"DA{suffix}",
            "district": "Nashik",
            "state": "Maharashtra",
        },
    )
    assert first_constituency_response.status_code == 201, first_constituency_response.text
    first_constituency_id = first_constituency_response.json()["id"]

    second_constituency_response = postgres_client.post(
        "/api/v1/constituencies",
        json={
            "name": "Development Work Document Scope B",
            "code": f"DB{suffix}",
            "district": "Nashik",
            "state": "Maharashtra",
        },
    )
    assert second_constituency_response.status_code == 201, second_constituency_response.text
    second_constituency_id = second_constituency_response.json()["id"]

    work_response = postgres_client.post(
        "/api/v1/development-works",
        json={
            "title": "Scoped document link acceptance work",
            "category": "road",
            "constituency_id": first_constituency_id,
            "financial_year": "2026-27",
        },
    )
    assert work_response.status_code == 201, work_response.text
    work_id = work_response.json()["id"]

    allowed_document = Document(
        title=f"Allowed scoped document {suffix}",
        status="active",
        created_by=admin.id,
        updated_by=admin.id,
        document_metadata={
            "access_scope": {
                "geography": {
                    "level": "constituency",
                    "identifier": first_constituency_id,
                },
                "organization": None,
            },
            "data_classification": "internal",
        },
    )
    other_scope_document = Document(
        title=f"Other constituency document {suffix}",
        status="active",
        created_by=admin.id,
        updated_by=admin.id,
        document_metadata={
            "access_scope": {
                "geography": {
                    "level": "constituency",
                    "identifier": second_constituency_id,
                },
                "organization": None,
            },
            "data_classification": "internal",
        },
    )
    db.add_all([allowed_document, other_scope_document])
    db.flush()

    role = Role(
        name=f"Development Work Scoped Document Role {suffix}",
        description="Isolated test role for document-link scope enforcement",
        is_system_role=False,
    )
    scoped_user = User(
        full_name="Development Work Scoped Document User",
        username=f"dw_doc_scope_{uuid4().hex}",
        password_hash="not-a-real-password-hash",
        is_active=True,
        is_super_admin=False,
    )
    db.add_all([role, scoped_user])
    db.flush()

    permission_ids = []
    for code in ("development.view", "development.manage", "documents.view"):
        permission = db.scalar(select(Permission).where(Permission.code == code))
        if permission is None:
            permission = Permission(
                code=code,
                description=f"Development document scope test permission: {code}",
            )
            db.add(permission)
            db.flush()
        permission_ids.append(permission.id)

    db.add(UserRole(user_id=scoped_user.id, role_id=role.id))
    db.add_all([
        RolePermission(role_id=role.id, permission_id=permission_id)
        for permission_id in permission_ids
    ])
    db.commit()

    resolver = FakeDevelopmentScopeResolver([
        ScopeGrant(
            geography=GeographyScope(
                GeographyLevel.CONSTITUENCY,
                first_constituency_id,
            )
        )
    ])
    previous_resolver = getattr(main.app.state, "scope_grant_resolver", None)
    monkeypatch.setattr(settings, "SCOPE_ASSIGNMENTS_ENABLED", True)
    main.app.state.scope_grant_resolver = resolver
    main.app.dependency_overrides[get_current_user] = lambda: scoped_user

    try:
        allowed_link = postgres_client.post(
            f"/api/v1/development-works/{work_id}/documents/{allowed_document.id}"
        )
        assert allowed_link.status_code == 201, allowed_link.text

        persisted_link = db.scalar(
            select(DevelopmentWorkDocument).where(
                DevelopmentWorkDocument.work_id == work_id,
                DevelopmentWorkDocument.document_id == allowed_document.id,
            )
        )
        assert persisted_link is not None
        assert persisted_link.added_by_id == scoped_user.id

        denied_link = postgres_client.post(
            f"/api/v1/development-works/{work_id}/documents/{other_scope_document.id}"
        )
        assert denied_link.status_code == 403

        listed = postgres_client.get(
            f"/api/v1/development-works/{work_id}/documents"
        )
        assert listed.status_code == 200, listed.text
        assert [item["document_id"] for item in listed.json()] == [
            str(allowed_document.id)
        ]

        detached = postgres_client.delete(
            f"/api/v1/development-works/{work_id}/documents/{allowed_document.id}"
        )
        assert detached.status_code == 204
        assert db.scalar(
            select(DevelopmentWorkDocument).where(
                DevelopmentWorkDocument.work_id == work_id,
                DevelopmentWorkDocument.document_id == allowed_document.id,
            )
        ) is None
    finally:
        main.app.dependency_overrides[get_current_user] = lambda: admin
        if previous_resolver is None:
            if hasattr(main.app.state, "scope_grant_resolver"):
                delattr(main.app.state, "scope_grant_resolver")
        else:
            main.app.state.scope_grant_resolver = previous_resolver
