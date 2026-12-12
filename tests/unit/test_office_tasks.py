from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api.routes.office_tasks import get_task
from app.core.access_scope import GeographyLevel, GeographyScope, OrganizationLevel, OrganizationScope, ScopeGrant
from app.core import permissions
from app.models import OfficeTask, OfficeTaskAssignmentHistory, OfficeTaskFollowUp, OfficeTaskGrievanceLink, OfficeTaskStatusHistory, User
from app.schemas.office_task import OfficeTaskCreate, OfficeTaskUpdate
from app.schemas.office_task_follow_up import OfficeTaskFollowUpCreate, OfficeTaskFollowUpUpdate
from app.services.office_tasks import ALLOWED_TASK_TRANSITIONS, OfficeTaskService


class FakeRepository:
    def __init__(self):
        self.db = SimpleNamespace(flush=lambda: None)
        self.item = SimpleNamespace(
            id=uuid4(), status="open", priority="normal", assigned_to_id=None,
            due_at=None, constituency_id=uuid4(), area_id=None,
            department_id=None, office_id=None, completed_at=None,
        )
        self.histories = []
        self.assignments = []
        self.documents = {}
        self.links = {}
        self.grievances = {}
        self.grievance_links_store = {}
        self.follow_up_store = {}
        self.active_users = {}

    def validate_references(self, payload):
        return True, None

    def add(self, item):
        self.item = item
        if item.id is None:
            item.id = uuid4()
        return item

    def add_history(self, history):
        self.histories.append(history)
        return history

    def add_assignment_history(self, history):
        self.assignments.append(history)
        return history

    def assignment_history(self, task_id):
        return self.assignments

    def get_document(self, document_id):
        return self.documents.get(document_id)

    def attachment(self, task_id, document_id):
        return self.links.get((task_id, document_id))

    def add_attachment(self, link):
        self.links[(link.task_id, link.document_id)] = link
        return link

    def attachments(self, task_id):
        return [link for (linked_task, _), link in self.links.items() if linked_task == task_id]

    def remove_attachment(self, link):
        self.links.pop((link.task_id, link.document_id), None)

    def get(self, task_id, for_update=False):
        return self.item if self.item.id == task_id else None

    def history(self, task_id):
        return self.histories

    def get_grievance(self, grievance_id):
        return self.grievances.get(grievance_id)

    def grievance_link(self, task_id, grievance_id):
        return self.grievance_links_store.get((task_id, grievance_id))

    def grievance_links(self, task_id):
        return [link for (linked_task, _), link in self.grievance_links_store.items() if linked_task == task_id]

    def add_grievance_link(self, link):
        self.grievance_links_store[(link.task_id, link.grievance_id)] = link
        return link

    def remove_grievance_link(self, link):
        self.grievance_links_store.pop((link.task_id, link.grievance_id), None)

    def get_active_user(self, user_id):
        return self.active_users.get(user_id)

    def add_follow_up(self, follow_up):
        follow_up.id = follow_up.id or uuid4()
        self.follow_up_store[(follow_up.task_id, follow_up.id)] = follow_up
        return follow_up

    def follow_up(self, task_id, follow_up_id, for_update=False):
        return self.follow_up_store.get((task_id, follow_up_id))

    def follow_ups(self, task_id):
        return [item for (linked_task, _), item in self.follow_up_store.items() if linked_task == task_id]


def test_schema_normalizes_and_requires_department_for_office():
    with pytest.raises(ValueError):
        OfficeTaskCreate(title="  ", constituency_id=uuid4())
    with pytest.raises(ValueError):
        OfficeTaskCreate(title="Task", constituency_id=uuid4(), office_id=uuid4())
    payload = OfficeTaskCreate(title="  Follow up  ", constituency_id=uuid4())
    assert payload.title == "Follow up"


def test_create_records_initial_status_and_validates_timezone():
    repo = FakeRepository()
    service = OfficeTaskService(repo)
    payload = OfficeTaskCreate(
        title="Follow up", constituency_id=uuid4(),
        due_at=datetime(2030, 1, 1, tzinfo=timezone.utc),
    )
    task = service.create(payload, uuid4())
    assert task.status == "open"
    assert repo.histories[0].from_status is None
    assert repo.histories[0].to_status == "open"


def test_create_records_initial_owner_in_assignment_history():
    repo = FakeRepository()
    service = OfficeTaskService(repo)
    assignee = uuid4()
    payload = OfficeTaskCreate(title="Follow up", constituency_id=uuid4(), assigned_to_id=assignee)
    task = service.create(payload, uuid4())
    assert repo.assignments[0].task_id == task.id
    assert repo.assignments[0].from_user_id is None
    assert repo.assignments[0].to_user_id == assignee


def test_status_transitions_are_restricted_and_history_is_append_only():
    repo = FakeRepository()
    service = OfficeTaskService(repo)
    actor = uuid4()
    update = OfficeTaskUpdate(status="in_progress")
    task, _, previous = service.update(repo.item.id, update, actor)
    assert previous == "open" and task.status == "in_progress"
    assert repo.histories[-1].from_status == "open"
    assert repo.histories[-1].to_status == "in_progress"
    replacement = uuid4()
    service.update(task.id, OfficeTaskUpdate(assigned_to_id=replacement), actor)
    assert repo.assignments[-1].from_user_id is None
    assert repo.assignments[-1].to_user_id == replacement
    assert ALLOWED_TASK_TRANSITIONS["completed"] == {"closed"}
    with pytest.raises(HTTPException) as error:
        service.update(task.id, OfficeTaskUpdate(status="open"), actor)
    assert error.value.status_code == 409


def test_task_grievance_link_is_idempotent_and_never_copies_case_content():
    repo = FakeRepository()
    service = OfficeTaskService(repo)
    task = repo.item
    grievance_id = uuid4()
    repo.grievances[grievance_id] = SimpleNamespace(
        id=grievance_id,
        constituency_id=task.constituency_id,
        area_id=task.area_id,
        department_id=task.department_id,
        content_encrypted=b"private-ciphertext",
        contact_encrypted=b"private-contact-ciphertext",
    )

    first = service.link_grievance(task, grievance_id, uuid4())
    second = service.link_grievance(task, grievance_id, uuid4())

    assert first is second
    assert first.task_id == task.id
    assert first.grievance_id == grievance_id
    assert not hasattr(first, "content_encrypted")
    assert not hasattr(first, "contact_encrypted")
    assert len(repo.grievance_links(task.id)) == 1


def test_task_grievance_link_rejects_cross_scope_and_missing_grievance():
    repo = FakeRepository()
    service = OfficeTaskService(repo)
    task = repo.item
    grievance_id = uuid4()
    repo.grievances[grievance_id] = SimpleNamespace(
        id=grievance_id, constituency_id=uuid4(), area_id=None, department_id=None,
    )

    with pytest.raises(HTTPException) as mismatch:
        service.link_grievance(task, grievance_id, uuid4())
    assert mismatch.value.status_code == 404
    with pytest.raises(HTTPException) as missing:
        service.link_grievance(task, uuid4(), uuid4())
    assert missing.value.status_code == 404
    assert repo.grievance_links(task.id) == []


def test_task_grievance_link_can_be_removed_without_touching_grievance():
    repo = FakeRepository()
    service = OfficeTaskService(repo)
    task = repo.item
    grievance_id = uuid4()
    repo.grievances[grievance_id] = SimpleNamespace(
        id=grievance_id, constituency_id=task.constituency_id,
        area_id=task.area_id, department_id=task.department_id,
        status="in_progress",
    )
    service.link_grievance(task, grievance_id, uuid4())
    service.unlink_grievance(task.id, grievance_id)
    assert repo.grievance_links(task.id) == []
    assert repo.grievances[grievance_id].status == "in_progress"


def test_follow_up_requires_timezone_and_creates_only_for_active_assignee():
    repo = FakeRepository()
    service = OfficeTaskService(repo)
    task = repo.item
    assignee = uuid4()
    repo.active_users[assignee] = SimpleNamespace(id=assignee, is_active=True)
    due_at = datetime(2031, 2, 3, 10, 0, tzinfo=timezone.utc)

    with pytest.raises(ValueError):
        OfficeTaskFollowUpCreate(due_at=datetime(2031, 2, 3, 10, 0))

    follow_up = service.create_follow_up(
        task, OfficeTaskFollowUpCreate(due_at=due_at, assigned_to_id=assignee), uuid4()
    )
    assert follow_up.task_id == task.id
    assert follow_up.due_at == due_at
    assert follow_up.assigned_to_id == assignee
    assert follow_up.status == "open"

    with pytest.raises(HTTPException) as inactive:
        service.create_follow_up(
            task, OfficeTaskFollowUpCreate(due_at=due_at, assigned_to_id=uuid4()), uuid4()
        )
    assert inactive.value.status_code == 400


def test_closed_or_cancelled_task_cannot_receive_new_follow_up():
    repo = FakeRepository()
    service = OfficeTaskService(repo)
    due_at = datetime(2031, 2, 3, 10, 0, tzinfo=timezone.utc)
    for state in ("closed", "cancelled"):
        repo.item.status = state
        with pytest.raises(HTTPException) as error:
            service.create_follow_up(
                repo.item, OfficeTaskFollowUpCreate(due_at=due_at), uuid4()
            )
        assert error.value.status_code == 409
    assert repo.follow_ups(repo.item.id) == []


def test_follow_up_completion_is_one_way_and_auditable_timestamp_is_set():
    repo = FakeRepository()
    service = OfficeTaskService(repo)
    due_at = datetime(2031, 2, 3, 10, 0, tzinfo=timezone.utc)
    follow_up = service.create_follow_up(
        repo.item, OfficeTaskFollowUpCreate(due_at=due_at), uuid4()
    )

    completed = service.update_follow_up(
        repo.item.id, follow_up.id, OfficeTaskFollowUpUpdate(status="completed")
    )
    assert completed.status == "completed"
    assert completed.completed_at is not None and completed.completed_at.tzinfo is not None
    with pytest.raises(HTTPException) as reopen:
        service.update_follow_up(
            repo.item.id, follow_up.id, OfficeTaskFollowUpUpdate(status="cancelled")
        )
    assert reopen.value.status_code == 409


def test_follow_up_can_be_cancelled_without_completing_it():
    repo = FakeRepository()
    service = OfficeTaskService(repo)
    follow_up = service.create_follow_up(
        repo.item,
        OfficeTaskFollowUpCreate(due_at=datetime(2031, 2, 3, tzinfo=timezone.utc)),
        uuid4(),
    )
    cancelled = service.update_follow_up(
        repo.item.id, follow_up.id, OfficeTaskFollowUpUpdate(status="cancelled")
    )
    assert cancelled.status == "cancelled"
    assert cancelled.completed_at is None


def test_task_model_has_persistent_indexes_and_schema_without_database():

    assert OfficeTask.__table__.schema == "coordination"
    assert OfficeTaskStatusHistory.__table__.schema == "coordination"
    assert "ix_office_tasks_scope_status_due" in {index.name for index in OfficeTask.__table__.indexes}
    assert OfficeTaskAssignmentHistory.__table__.schema == "coordination"
    assert OfficeTaskGrievanceLink.__table__.schema == "coordination"
    assert {column.name for column in OfficeTaskGrievanceLink.__table__.columns} == {
        "id", "task_id", "grievance_id", "added_by_id", "created_at",
    }
    assert OfficeTaskFollowUp.__table__.schema == "coordination"
    assert {index.name for index in OfficeTaskFollowUp.__table__.indexes} == {
        "ix_office_task_follow_ups_task_status_due",
        "ix_office_task_follow_ups_assignee_status_due",
    }


class FakeScopeResolver:
    def __init__(self, grant=None, broken=False):
        self.grant = grant
        self.broken = broken

    def resolve(self, user_id):
        if self.broken:
            raise RuntimeError("simulated resolver failure")
        return () if self.grant is None else (self.grant,)

    def is_super_admin(self, user_id):
        return False


def make_api_app(task, resolver):
    current_user = User(id=uuid4(), full_name="Tester", username="tester", password_hash="x")
    service = SimpleNamespace(get=lambda task_id: task)
    return service, current_user, resolver


def test_api_detail_requires_exact_scope_and_denies_resolver_errors():
    constituency = uuid4()
    department = uuid4()
    task = SimpleNamespace(
        id=uuid4(), title="Task", description=None, constituency_id=constituency,
        area_id=None, department_id=department, office_id=None,
        assigned_to_id=None, created_by_id=uuid4(), priority="normal", status="open",
        due_at=None, completed_at=None,
        created_at=datetime.now(timezone.utc), updated_at=datetime.now(timezone.utc),
    )
    matching = ScopeGrant(
        geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(constituency)),
        organization=OrganizationScope(OrganizationLevel.DEPARTMENT, str(department)),
    )
    service, user, resolver = make_api_app(task, FakeScopeResolver(matching))
    assert get_task(task.id, service, user, resolver) is task
    service, user, resolver = make_api_app(task, FakeScopeResolver())
    with pytest.raises(HTTPException) as denied:
        get_task(task.id, service, user, resolver)
    assert denied.value.status_code == 403
    service, user, resolver = make_api_app(task, FakeScopeResolver(broken=True))
    with pytest.raises(HTTPException) as unavailable:
        get_task(task.id, service, user, resolver)
    assert unavailable.value.status_code == 503


def test_api_denies_cross_geography_and_cross_department():
    constituency = uuid4()
    department = uuid4()
    task = SimpleNamespace(
        id=uuid4(), title="Task", description=None, constituency_id=constituency,
        area_id=None, department_id=department, office_id=None,
        assigned_to_id=None, created_by_id=uuid4(), priority="normal", status="open",
        due_at=None, completed_at=None, created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    for geo, org in (
        (uuid4(), department),
        (constituency, uuid4()),
    ):
        grant = ScopeGrant(
            geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(geo)),
            organization=OrganizationScope(OrganizationLevel.DEPARTMENT, str(org)),
        )
        service, user, resolver = make_api_app(task, FakeScopeResolver(grant))
        with pytest.raises(HTTPException) as denied:
            get_task(task.id, service, user, resolver)
        assert denied.value.status_code == 403


def test_task_document_link_requires_exact_document_scope_and_is_idempotent():
    repo = FakeRepository()
    service = OfficeTaskService(repo)
    task = repo.item
    task.constituency_id = uuid4()
    doc_id = uuid4()
    repo.documents[doc_id] = SimpleNamespace(
        id=doc_id, status="active", document_metadata={"access_scope": {
            "geography": {"level": "constituency", "identifier": str(task.constituency_id).lower()},
            "organization": None,
        }},
    )
    first = service.attach_document(task, doc_id, uuid4())
    second = service.attach_document(task, doc_id, uuid4())
    assert first is second
    assert len(repo.links) == 1
    repo.documents[doc_id].document_metadata["access_scope"]["geography"]["identifier"] = str(uuid4())
    with pytest.raises(HTTPException) as error:
        service.attach_document(task, doc_id, uuid4())
    assert error.value.status_code == 403


def test_office_task_rbac_denies_unassigned_non_admin(monkeypatch):
    current_user = SimpleNamespace(id=uuid4())
    monkeypatch.setattr(permissions, "user_is_super_admin", lambda db, user_id: False)
    monkeypatch.setattr(permissions, "user_has_permission", lambda db, user_id, code: False)
    checker = permissions.require_permission("office_tasks.manage")
    with pytest.raises(HTTPException) as error:
        checker(current_user=current_user, db=object())
    assert error.value.status_code == 403


def test_super_admin_membership_bypasses_non_sensitive_task_permission(monkeypatch):
    current_user = SimpleNamespace(id=uuid4())
    monkeypatch.setattr(permissions, "user_is_super_admin", lambda db, user_id: True)
    monkeypatch.setattr(permissions, "user_has_permission", lambda db, user_id, code: False)
    checker = permissions.require_permission("office_tasks.manage")
    assert checker(current_user=current_user, db=object()) is current_user



def test_list_tasks_overdue_filter_passes_timezone_aware_cutoff(monkeypatch):
    from app.api.routes import office_tasks as routes

    captured = {}
    class Service:
        def list(self, **kwargs):
            captured.update(kwargs)
            return []

    monkeypatch.setattr(routes, "has_scope_administration_bypass", lambda user_id, resolver: True)
    result = routes.list_tasks(
        overdue=True, service=Service(), current_user=SimpleNamespace(id=uuid4()),
        scope_resolver=object(),
    )
    assert result == []
    assert isinstance(captured["overdue_at"], datetime)
    assert captured["overdue_at"].tzinfo is not None


def test_update_task_audit_serializes_datetime_values(monkeypatch):
    from app.api.routes import office_tasks as routes

    actor = SimpleNamespace(id=uuid4())
    task = SimpleNamespace(
        id=uuid4(), status="open", priority="normal", assigned_to_id=None,
        due_at=None, constituency_id=uuid4(), department_id=None, office_id=None,
    )
    due_at = datetime(2030, 1, 2, tzinfo=timezone.utc)
    class Service:
        def get(self, task_id):
            return task
        def update(self, task_id, payload, actor_id):
            return task, {"due_at": due_at, "priority": "high"}, "open"

    class DB:
        def flush(self): pass
        def commit(self): pass
        def rollback(self): pass

    captured = {}
    monkeypatch.setattr(routes, "has_scope_administration_bypass", lambda user_id, resolver: True)
    monkeypatch.setattr(routes, "_audit", lambda *args, **kwargs: captured.update(kwargs))
    request = SimpleNamespace(client=None, state=SimpleNamespace(request_id="request-1"), headers={})
    result = routes.update_task(
        task_id=task.id, payload=OfficeTaskUpdate(priority="high"), request=request,
        db=DB(), service=Service(), current_user=actor, scope_resolver=object(),
    )
    assert result is task
    assert captured["after"]["due_at"] == due_at.isoformat()


def test_completion_timestamp_is_set_and_preserved_when_task_is_closed():
    repo = FakeRepository()
    service = OfficeTaskService(repo)
    actor = uuid4()
    repo.item.status = "in_progress"

    task, _, previous = service.update(repo.item.id, OfficeTaskUpdate(status="completed"), actor)
    completed_at = task.completed_at
    assert previous == "in_progress"
    assert completed_at is not None and completed_at.tzinfo is not None
    assert repo.histories[-1].from_status == "in_progress"
    assert repo.histories[-1].to_status == "completed"

    task, _, previous = service.update(repo.item.id, OfficeTaskUpdate(status="closed"), actor)
    assert previous == "completed"
    assert task.completed_at == completed_at


def test_assignment_can_be_cleared_and_history_records_previous_assignee():
    repo = FakeRepository()
    service = OfficeTaskService(repo)
    actor = uuid4()
    previous_assignee = uuid4()
    repo.item.assigned_to_id = previous_assignee

    task, changes, _ = service.update(repo.item.id, OfficeTaskUpdate(assigned_to_id=None), actor)

    assert task.assigned_to_id is None
    assert changes == {"assigned_to_id": None}
    assert repo.assignments[-1].from_user_id == previous_assignee
    assert repo.assignments[-1].to_user_id is None


def test_update_rejects_timezone_naive_due_date_without_mutating_task():
    repo = FakeRepository()
    service = OfficeTaskService(repo)
    original_due_at = repo.item.due_at
    naive_due_at = datetime(2030, 1, 1, 12, 0)

    with pytest.raises(HTTPException) as error:
        service.update(repo.item.id, OfficeTaskUpdate(due_at=naive_due_at), uuid4())

    assert error.value.status_code == 422
    assert repo.item.due_at == original_due_at
