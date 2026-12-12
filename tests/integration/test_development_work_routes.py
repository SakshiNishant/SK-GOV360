from types import SimpleNamespace
from uuid import uuid4
import inspect

import pytest
from fastapi import HTTPException

from app.api.routes import development_works as routes
from app.core.access_scope import GeographyLevel, GeographyScope, ScopeGrant
from app.schemas.development_work import DevelopmentWorkCreate


class FakeDB:
    def __init__(self):
        self.commits = 0
        self.rollbacks = 0

    def flush(self):
        pass

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


class FakeResolver:
    def __init__(self, grants=(), admin=False, broken=False):
        self.grants = grants
        self.admin = admin
        self.broken = broken

    def resolve(self, user_id):
        if self.broken:
            raise RuntimeError("resolver unavailable")
        return self.grants

    def is_super_admin(self, user_id):
        return self.admin


class FakeService:
    def __init__(self, constituency):
        self.repository = SimpleNamespace(get_constituency=lambda _id: constituency)
        self.created = None

    def create(self, payload, actor_id):
        self.created = SimpleNamespace(
            id=uuid4(), status="planned", progress_percent=0,
            constituency_id=payload.constituency_id,
            department_id=payload.department_id, office_id=payload.office_id,
            estimated_cost=payload.estimated_cost, approved_budget=payload.approved_budget,
        )
        return self.created


def request_stub():
    return SimpleNamespace(
        client=SimpleNamespace(host="127.0.0.1"),
        state=SimpleNamespace(request_id="test-request"),
        headers={"user-agent": "test"},
    )


def test_create_work_route_checks_scope_audits_and_commits_atomically(monkeypatch):
    constituency_id = uuid4()
    constituency = SimpleNamespace(id=constituency_id, is_active=True, district="Nashik", state="Maharashtra")
    payload = DevelopmentWorkCreate(
        title="Road repair", category="Road", constituency_id=constituency_id,
    )
    service = FakeService(constituency)
    db = FakeDB()
    user = SimpleNamespace(id=uuid4())
    resolver = FakeResolver((ScopeGrant(
        geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(constituency_id)),
    ),))
    events = []
    monkeypatch.setattr(routes, "_audit", lambda *args, **kwargs: events.append((args, kwargs)))
    result = routes.create_work(payload, request_stub(), db, service, user, resolver)
    assert result is service.created
    assert db.commits == 1 and db.rollbacks == 0
    assert len(events) == 1
    assert events[0][0][4] == "DEVELOPMENT_WORK_CREATED"


def test_create_work_route_denies_missing_or_failed_scope_before_write():
    constituency_id = uuid4()
    constituency = SimpleNamespace(id=constituency_id, is_active=True, district="Nashik", state="Maharashtra")
    payload = DevelopmentWorkCreate(title="Bridge", category="Bridge", constituency_id=constituency_id)
    user = SimpleNamespace(id=uuid4())
    for resolver, expected in (
        (FakeResolver(), 403),
        (FakeResolver(broken=True), 503),
    ):
        service = FakeService(constituency)
        db = FakeDB()
        with pytest.raises(HTTPException) as error:
            routes.create_work(payload, request_stub(), db, service, user, resolver)
        assert error.value.status_code == expected
        assert service.created is None
        assert db.commits == 0


def test_existing_development_permission_codes_are_used_without_new_role_grants():
    paths = {route.path for route in routes.router.routes}
    assert "/api/v1/development-works" in paths
    assert "/api/v1/development-works/{work_id}/milestones" in paths
    assert "/api/v1/development-works/{work_id}/documents/{document_id}" in paths
    def permission_code(endpoint, parameter):
        dependency = inspect.signature(endpoint).parameters[parameter].default.dependency
        return next(cell.cell_contents for cell in dependency.__closure__ if isinstance(cell.cell_contents, str))
    assert permission_code(routes.list_works, "current_user") == "development.view"
    assert permission_code(routes.create_work, "current_user") == "development.manage"
