from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.api.routes import departments as department_routes
from app.api.routes import grievances as grievance_routes
from app.core import permissions as permission_dependencies
from app.core.access_scope import (
    GeographyLevel, GeographyScope, OrganizationLevel, OrganizationScope, ScopeGrant,
)
from app.core.config import settings
from app.core.scope_authorization import get_scope_resolver


class FakeResolver:
    def __init__(self, grants=(), assigned=True, failure=False, super_admin=False):
        self.grants = grants
        self.assigned = assigned
        self.failure = failure
        self.super_admin = super_admin

    def resolve(self, user_id):
        if self.failure:
            return None
        return self.grants

    def is_record_assigned(self, user_id, resource_type, record_id):
        return self.assigned

    def is_super_admin(self, user_id):
        return self.super_admin


class FakeDB:
    def commit(self):
        pass

    def rollback(self):
        pass


def principal_and_resolver(monkeypatch, permissions, resolver):
    user = SimpleNamespace(id=uuid4(), full_name="Scope user", username="scope_user")
    monkeypatch.setattr(permission_dependencies, "user_is_super_admin", lambda db, user_id: False)
    monkeypatch.setattr(permission_dependencies, "user_has_permission", lambda db, user_id, code: code in permissions)
    return user, resolver


def request():
    return Request({
        "type": "http", "http_version": "1.1", "method": "GET", "scheme": "http",
        "path": "/test", "raw_path": b"/test", "query_string": b"",
        "headers": [(b"user-agent", b"scope-test")], "client": ("127.0.0.1", 1234),
        "server": ("testserver", 80),
    })


def item(assigned_to=None):
    return SimpleNamespace(
        id=uuid4(), reference_code="GRV-TEST-0001", constituency_id=CONSTITUENCY,
        area_id=None, department_id=DEPARTMENT, assigned_to_id=assigned_to,
        created_by_id=uuid4(), category="water_supply", priority="normal", status="submitted",
        language="mr", channel="office", created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc), assigned_at=None, resolved_at=None,
    )


CONSTITUENCY = uuid4()
DEPARTMENT = uuid4()
OFFICE = uuid4()


def grievance_grant():
    return ScopeGrant(
        geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(CONSTITUENCY)),
        organization=OrganizationScope(OrganizationLevel.DEPARTMENT, str(DEPARTMENT)),
    )


def test_grievance_contact_requires_scope_and_explicit_sensitive_permission(monkeypatch):
    record = item()
    service = SimpleNamespace(
        get=lambda _: record,
        read_contact=lambda _: {"citizen_name": "Citizen", "citizen_mobile": None, "citizen_email": None},
    )
    events = []
    monkeypatch.setattr(grievance_routes, "create_audit_log", lambda **kwargs: events.append(kwargs))
    user, resolver = principal_and_resolver(
        monkeypatch, {"grievances.view", "grievances.contact.view"}, FakeResolver([grievance_grant()])
    )

    response = grievance_routes.get_grievance_contact(
        record.id, request(), FakeDB(), service, user, user, resolver
    )

    assert response["citizen_name"] == "Citizen"
    assert events[0]["action"] == "GRIEVANCE_CONTACT_VIEWED"


def test_grievance_content_is_denied_for_cross_scope(monkeypatch):
    record = item()
    service = SimpleNamespace(get=lambda _: record, read_content=lambda _: pytest.fail("must not decrypt"))
    wrong = ScopeGrant(
        geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(uuid4())),
        organization=OrganizationScope(OrganizationLevel.DEPARTMENT, str(DEPARTMENT)),
    )
    user, resolver = principal_and_resolver(
        monkeypatch, {"grievances.view", "grievances.content.view"}, FakeResolver([wrong])
    )

    with pytest.raises(HTTPException) as error:
        grievance_routes.get_grievance_content(
            record.id, request(), FakeDB(), service, user, user, resolver
        )

    assert error.value.status_code == 403


def test_grievance_content_requires_its_own_permission_and_matching_scope(monkeypatch):
    record = item()
    content = {"subject": "Subject", "description": "Narrative", "resolution_summary": None}
    service = SimpleNamespace(get=lambda _: record, read_content=lambda _: content)
    user, resolver = principal_and_resolver(
        monkeypatch,
        {"grievances.view", "grievances.content.view"},
        FakeResolver([grievance_grant()]),
    )
    monkeypatch.setattr(grievance_routes, "create_audit_log", lambda **kwargs: None)

    result = grievance_routes.get_grievance_content(
        record.id, request(), FakeDB(), service, user, user, resolver
    )

    assert result == content


def test_grievance_missing_scope_is_denied_before_decryption(monkeypatch):
    record = item()
    service = SimpleNamespace(get=lambda _: record, read_contact=lambda _: pytest.fail("must not decrypt"))
    user, resolver = principal_and_resolver(
        monkeypatch,
        {"grievances.view", "grievances.contact.view"},
        FakeResolver([]),
    )

    with pytest.raises(HTTPException) as error:
        grievance_routes.get_grievance_contact(
            record.id, request(), FakeDB(), service, user, user, resolver
        )
    assert error.value.status_code == 403


def test_assigned_grievance_requires_individual_assignment_and_fails_closed(monkeypatch):
    record = item(assigned_to=uuid4())
    service = SimpleNamespace(get=lambda _: record, read_contact=lambda _: pytest.fail("must not decrypt"))
    user, resolver = principal_and_resolver(
        monkeypatch,
        {"grievances.view", "grievances.contact.view"},
        FakeResolver([grievance_grant()], assigned=False),
    )

    with pytest.raises(HTTPException) as error:
        grievance_routes.get_grievance_contact(
            record.id, request(), FakeDB(), service, user, user, resolver
        )

    assert error.value.status_code == 403


def test_record_assignment_source_failure_returns_503(monkeypatch):
    record = item(assigned_to=uuid4())
    service = SimpleNamespace(get=lambda _: record, read_contact=lambda _: pytest.fail("must not decrypt"))
    user, resolver = principal_and_resolver(
        monkeypatch,
        {"grievances.view", "grievances.contact.view"},
        FakeResolver([grievance_grant()], assigned=None),
    )

    with pytest.raises(HTTPException) as error:
        grievance_routes.get_grievance_contact(
            record.id, request(), FakeDB(), service, user, user, resolver
        )
    assert error.value.status_code == 503


def test_record_assignment_can_narrow_to_the_assigned_user(monkeypatch):
    record = item(assigned_to=uuid4())
    contact = {"citizen_name": "Citizen", "citizen_mobile": None, "citizen_email": None}
    service = SimpleNamespace(get=lambda _: record, read_contact=lambda _: contact)
    user, resolver = principal_and_resolver(
        monkeypatch,
        {"grievances.view", "grievances.contact.view"},
        FakeResolver([grievance_grant()], assigned=True),
    )
    monkeypatch.setattr(grievance_routes, "create_audit_log", lambda **kwargs: None)

    result = grievance_routes.get_grievance_contact(
        record.id, request(), FakeDB(), service, user, user, resolver
    )

    assert result == contact


def test_resolver_failure_returns_controlled_503(monkeypatch):
    record = item()
    service = SimpleNamespace(get=lambda _: record, read_contact=lambda _: pytest.fail("must not decrypt"))
    user, resolver = principal_and_resolver(
        monkeypatch,
        {"grievances.view", "grievances.contact.view"},
        FakeResolver(failure=True),
    )

    with pytest.raises(HTTPException) as error:
        grievance_routes.get_grievance_contact(
            record.id, request(), FakeDB(), service, user, user, resolver
        )

    assert error.value.status_code == 503
    assert "database" not in error.value.detail.lower()


def test_super_admin_does_not_bypass_sensitive_grievance_permission(monkeypatch):
    user, resolver = principal_and_resolver(monkeypatch, {"grievances.view"}, FakeResolver([grievance_grant()]))
    monkeypatch.setattr(permission_dependencies, "user_is_super_admin", lambda db, user_id: True)

    with pytest.raises(HTTPException) as error:
        permission_dependencies.require_permission("grievances.contact.view")(user, FakeDB())
    assert error.value.status_code == 403


def test_department_office_route_denies_unassigned_department(monkeypatch):
    payload = {"department_id": str(DEPARTMENT), "constituency_id": str(CONSTITUENCY), "name_en": "Office"}
    service = SimpleNamespace(create_office=lambda _: pytest.fail("must not create"))
    user, resolver = principal_and_resolver(monkeypatch, {"departments.manage"}, FakeResolver([]))

    from app.schemas.department import DepartmentOfficeCreate
    with pytest.raises(HTTPException) as error:
        department_routes.create_department_office(
            DepartmentOfficeCreate(**payload), request(), FakeDB(), service, user, resolver
        )
    assert error.value.status_code == 403


def test_unassigned_department_office_grant_cannot_cross_department(monkeypatch):
    service = SimpleNamespace(get=lambda _: pytest.fail("must deny before data lookup"))
    grant = ScopeGrant(organization=OrganizationScope(OrganizationLevel.DEPARTMENT, str(uuid4())))
    user, resolver = principal_and_resolver(monkeypatch, {"departments.view"}, FakeResolver([grant]))

    with pytest.raises(HTTPException) as error:
        department_routes.get_department(DEPARTMENT, service, user, resolver)
    assert error.value.status_code == 403


def test_department_update_requires_exact_assignment(monkeypatch):
    service = SimpleNamespace(get=lambda _: pytest.fail("must deny before data lookup"))
    grant = ScopeGrant(organization=OrganizationScope(OrganizationLevel.DEPARTMENT, str(uuid4())))
    user, resolver = principal_and_resolver(monkeypatch, {"departments.manage"}, FakeResolver([grant]))

    with pytest.raises(HTTPException) as error:
        department_routes.update_department(DEPARTMENT, None, request(), FakeDB(), service, user, resolver)
    assert error.value.status_code == 403


def test_super_admin_membership_bypasses_ordinary_geographic_scope(monkeypatch):
    department = SimpleNamespace(id=DEPARTMENT)
    service = SimpleNamespace(get=lambda _: department)
    user, resolver = principal_and_resolver(
        monkeypatch, {"departments.view"}, FakeResolver([], super_admin=True)
    )

    assert department_routes.get_department(DEPARTMENT, service, user, resolver) is department


def test_super_admin_does_not_expand_individual_grievance_assignment(monkeypatch):
    user, resolver = principal_and_resolver(
        monkeypatch,
        {"grievances.view"},
        FakeResolver([grievance_grant()], assigned=False, super_admin=True),
    )
    record = item(assigned_to=uuid4())
    service = SimpleNamespace(get=lambda _: record)

    with pytest.raises(HTTPException) as error:
        grievance_routes.get_grievance(record.id, service, user, resolver)
    assert error.value.status_code == 403


def test_scope_feature_flag_false_disables_persistent_resolver_even_if_injected(monkeypatch):
    class AppState:
        scope_grant_resolver = FakeResolver([grievance_grant()])

    monkeypatch.setattr(settings, "SCOPE_ASSIGNMENTS_ENABLED", False)
    request_context = SimpleNamespace(app=SimpleNamespace(state=AppState()))
    resolver = get_scope_resolver(request_context, FakeDB())

    assert resolver.resolve(uuid4()) == ()


def test_constituency_collection_filters_to_exact_geography(monkeypatch):
    from app.api.routes import constituency as constituency_routes
    from app.core.access_scope import GeographyLevel, GeographyScope

    other_id = uuid4()
    scoped = SimpleNamespace(id=CONSTITUENCY)
    other = SimpleNamespace(id=other_id)
    service = SimpleNamespace(list=lambda: [scoped, other])
    grant = ScopeGrant(geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(CONSTITUENCY)))
    user, resolver = principal_and_resolver(monkeypatch, {"constituency.view"}, FakeResolver([grant]))

    result = constituency_routes.list_constituencies(service, user, resolver)

    assert result == [scoped]
