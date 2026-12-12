from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.routes import departments as routes
from app.core.access_scope import GeographyLevel, GeographyScope, OrganizationLevel, OrganizationScope, ScopeGrant
from app.schemas.department import DepartmentOfficeUpdate
from app.services.department import DepartmentService


class FakeDB:
    def __init__(self):
        self.commits = 0
        self.rollbacks = 0
    def flush(self): pass
    def commit(self): self.commits += 1
    def rollback(self): self.rollbacks += 1


class FakeResolver:
    def __init__(self, grants): self.grants = grants
    def resolve(self, user_id): return self.grants
    def is_super_admin(self, user_id): return False


def office_record():
    return SimpleNamespace(
        id=uuid4(), department_id=uuid4(), constituency_id=uuid4(), area_id=uuid4(),
        name_en="Old Office", name_mr="???? ????????", name_hi=None,
        address="Old address", public_phone="02554-000000", public_email=None,
        is_active=True,
    )


def test_office_update_schema_normalizes_text_and_requires_changes():
    payload = DepartmentOfficeUpdate(name_en="  New Office  ", address="  New address  ", is_active=False)
    assert payload.name_en == "New Office"
    assert payload.address == "New address"
    assert payload.is_active is False
    with pytest.raises(ValidationError):
        DepartmentOfficeUpdate()
    with pytest.raises(ValidationError):
        DepartmentOfficeUpdate(name_en=None)
    with pytest.raises(ValidationError):
        DepartmentOfficeUpdate(is_active=None)


def test_service_updates_office_and_flushes_once():
    office = office_record()
    class Repo:
        def __init__(self): self.flushes = 0
        def get_office(self, office_id): return office if office_id == office.id else None
        def flush(self): self.flushes += 1
    repo = Repo()
    result = DepartmentService(repo).update_office(office.id, DepartmentOfficeUpdate(is_active=False, name_mr="??? ????????"))
    assert result is office
    assert office.is_active is False
    assert office.name_mr == "??? ????????"
    assert repo.flushes == 1


def test_service_returns_404_for_missing_office():
    class Repo:
        def get_office(self, office_id): return None
    with pytest.raises(HTTPException) as error:
        DepartmentService(Repo()).get_office(uuid4())
    assert error.value.status_code == 404


def test_update_office_route_scope_checks_audits_and_commits():
    office = office_record()
    db = FakeDB()
    actor = SimpleNamespace(id=uuid4())
    grants = (ScopeGrant(
        geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(office.constituency_id)),
        organization=OrganizationScope(OrganizationLevel.OFFICE, str(office.id)),
    ),)
    class Service:
        def get_office(self, office_id): return office
        def update_office(self, office_id, payload):
            for key, value in payload.model_dump(exclude_unset=True).items(): setattr(office, key, value)
            return office
    events = []
    original = routes.create_audit_log
    routes.create_audit_log = lambda **kwargs: events.append(kwargs)
    request = SimpleNamespace(client=None, state=SimpleNamespace(request_id="req-office"), headers={})
    try:
        result = routes.update_department_office(
            office.id, DepartmentOfficeUpdate(is_active=False, name_en="New Office"),
            request, db, Service(), actor, FakeResolver(grants),
        )
    finally:
        routes.create_audit_log = original
    assert result is office
    assert db.commits == 1 and db.rollbacks == 0
    assert len(events) == 1
    assert events[0]["action"] == "DEPARTMENT_OFFICE_UPDATED"
    assert events[0]["before_data"]["is_active"] is True
    assert events[0]["after_data"]["is_active"] is False
    assert events[0]["after_data"]["name_en"] == "New Office"


def test_update_office_route_denies_wrong_geographic_scope_without_write():
    office = office_record()
    db = FakeDB()
    actor = SimpleNamespace(id=uuid4())
    grants = (ScopeGrant(
        geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(uuid4())),
        organization=OrganizationScope(OrganizationLevel.OFFICE, str(office.id)),
    ),)
    class Service:
        def get_office(self, office_id): return office
        def update_office(self, office_id, payload): pytest.fail("update must not run after scope denial")
    request = SimpleNamespace(client=None, state=SimpleNamespace(request_id="req-office"), headers={})
    with pytest.raises(HTTPException) as error:
        routes.update_department_office(
            office.id, DepartmentOfficeUpdate(is_active=False), request, db,
            Service(), actor, FakeResolver(grants),
        )
    assert error.value.status_code == 403
    assert db.commits == 0
    assert db.rollbacks == 1



def test_inactive_office_listing_requires_department_manage_permission(monkeypatch):
    actor = SimpleNamespace(id=uuid4())
    db = object()
    class Service:
        def list_offices(self, constituency_id, include_inactive=False):
            pytest.fail("service must not run before inactive-list permission check")
    monkeypatch.setattr(routes, "user_is_super_admin", lambda db, user_id: False)
    monkeypatch.setattr(routes, "user_has_permission", lambda db, user_id, code: False)
    with pytest.raises(HTTPException) as error:
        routes.list_department_offices(uuid4(), True, db, Service(), actor, FakeResolver(()))
    assert error.value.status_code == 403


def test_super_admin_can_list_inactive_offices(monkeypatch):
    actor = SimpleNamespace(id=uuid4())
    constituency_id = uuid4()
    expected = [office_record()]
    calls = []
    class Service:
        def list_offices(self, requested_constituency, include_inactive=False):
            calls.append((requested_constituency, include_inactive))
            return expected
    monkeypatch.setattr(routes, "user_is_super_admin", lambda db, user_id: True)
    monkeypatch.setattr(routes, "user_has_permission", lambda db, user_id, code: False)
    monkeypatch.setattr(routes, "has_scope_administration_bypass", lambda user_id, resolver: True)
    result = routes.list_department_offices(constituency_id, True, object(), Service(), actor, FakeResolver(()))
    assert result == expected
    assert calls == [(constituency_id, True)]
