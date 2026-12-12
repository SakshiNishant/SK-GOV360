from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

from starlette.requests import Request

from app.api.routes import access_scopes
from app.schemas.access_scope import ScopeAssignmentCreate, ScopeAssignmentUpdate
from app.services.access_scopes import AccessScopeService


class FakeRepository:
    def __init__(self):
        self.user = SimpleNamespace(id=uuid4(), is_active=True)
        self.constituency = SimpleNamespace(id=uuid4())
        self.items = []

    def get_user(self, user_id):
        return self.user if user_id == self.user.id else None

    def get_active_constituency(self, constituency_id):
        return self.constituency if constituency_id == self.constituency.id else None

    def get_by_scope_key(self, user_id, scope_key):
        return next((item for item in self.items if item.user_id == user_id and item.scope_key == scope_key and item.revoked_at is None), None)

    def add(self, assignment):
        assignment.id = uuid4()
        assignment.created_at = datetime.now(timezone.utc)
        assignment.updated_at = assignment.created_at
        assignment.revoked_at = None
        self.items.append(assignment)
        return assignment

    def get(self, assignment_id):
        return next((item for item in self.items if item.id == assignment_id), None)

    def get_for_update(self, assignment_id):
        return self.get(assignment_id)

    def flush(self):
        return None

    def list_for_user(self, user_id, include_inactive=False):
        return [item for item in self.items if item.user_id == user_id]


class FakeDB:
    def __init__(self):
        self.commits = 0
        self.rollbacks = 0

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


def _request():
    return Request(
        {
            "type": "http",
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/api/v1/access-scopes",
            "raw_path": b"/api/v1/access-scopes",
            "query_string": b"",
            "headers": [(b"user-agent", b"scope-test")],
            "client": ("127.0.0.1", 12345),
            "server": ("testserver", 80),
        }
    )


def _payload(repository):
    return ScopeAssignmentCreate(
        geography_level="constituency",
        constituency_id=repository.constituency.id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        reason="Authorized office coverage",
    )


def test_grant_api_commits_only_with_mandatory_audit(monkeypatch):
    repository = FakeRepository()
    service = AccessScopeService(repository)
    db = FakeDB()
    actor = SimpleNamespace(id=uuid4())
    audit_events = []
    monkeypatch.setattr(
        access_scopes,
        "create_audit_log",
        lambda **event: audit_events.append(event),
    )

    assignment = access_scopes.grant_user_scope(
        user_id=repository.user.id,
        payload=_payload(repository),
        request=_request(),
        db=db,
        service=service,
        actor=actor,
    )

    assert assignment.user_id == repository.user.id
    assert db.commits == 1
    assert db.rollbacks == 0
    assert [event["action"] for event in audit_events] == ["ACCESS_SCOPE_GRANTED"]
    assert "scope_key" not in audit_events[0]["after_data"]


def test_grant_api_rolls_back_when_audit_fails(monkeypatch):
    repository = FakeRepository()
    service = AccessScopeService(repository)
    db = FakeDB()
    actor = SimpleNamespace(id=uuid4())

    def fail_audit(**event):
        raise RuntimeError("audit unavailable")

    monkeypatch.setattr(access_scopes, "create_audit_log", fail_audit)

    try:
        access_scopes.grant_user_scope(
            user_id=repository.user.id,
            payload=_payload(repository),
            request=_request(),
            db=db,
            service=service,
            actor=actor,
        )
    except RuntimeError as exc:
        assert str(exc) == "audit unavailable"
    else:
        raise AssertionError("Expected audit failure to abort assignment")

    assert db.commits == 0
    assert db.rollbacks == 1


def test_update_and_revoke_api_emit_audit_and_commit(monkeypatch):
    repository = FakeRepository()
    service = AccessScopeService(repository)
    db = FakeDB()
    actor = SimpleNamespace(id=uuid4())
    events = []
    monkeypatch.setattr(access_scopes, "create_audit_log", lambda **event: events.append(event))
    assignment = service.grant(repository.user.id, _payload(repository), actor.id)

    updated = access_scopes.update_scope_assignment(
        assignment_id=assignment.id,
        payload=ScopeAssignmentUpdate(expires_at=datetime.now(timezone.utc) + timedelta(days=4)),
        request=_request(),
        db=db,
        service=service,
        actor=actor,
    )
    revoked = access_scopes.revoke_scope_assignment(
        assignment_id=assignment.id,
        request=_request(),
        db=db,
        service=service,
        actor=actor,
    )

    assert updated.expires_at is not None
    assert revoked.revoked_at is not None
    assert db.commits == 2
    assert [event["action"] for event in events] == [
        "ACCESS_SCOPE_UPDATED",
        "ACCESS_SCOPE_REVOKED",
    ]
