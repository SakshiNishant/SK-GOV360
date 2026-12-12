from datetime import date, datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api.routes.development_works import _require_work_scope, get_work
from app.core.access_scope import GeographyLevel, GeographyScope, OrganizationLevel, OrganizationScope, ScopeGrant
from app.models import (
    DevelopmentWork, DevelopmentWorkMilestone, DevelopmentWorkProgressHistory,
    DevelopmentWorkStatusHistory, DevelopmentWorkTask,
)
from app.schemas.development_work import DevelopmentWorkCreate, DevelopmentWorkUpdate, WorkMilestoneUpdate
from app.services.development_works import DevelopmentWorkService, WORK_TRANSITIONS


class FakeRepository:
    def __init__(self):
        self.db = SimpleNamespace(flush=lambda: None)
        self.work = SimpleNamespace(
            id=uuid4(), status="planned", progress_percent=0,
            actual_completion_date=None, constituency_id=uuid4(), area_id=None,
            department_id=None, office_id=None, start_date=None,
            expected_completion_date=None, estimated_cost=None, approved_budget=None,
            district="nashik", state="maharashtra", title="Work",
        )
        self.statuses = []
        self.progress = []
        self.milestone = SimpleNamespace(
            id=uuid4(), work_id=self.work.id, status="pending", completed_at=None,
        )
        self.documents = {}
        self.document_links_by_key = {}
        self.tasks = {}
        self.task_links_by_key = {}

    def validate_references(self, payload):
        return True, None

    def get(self, work_id, for_update=False):
        return self.work if work_id == self.work.id else None

    def add(self, item):
        self.work = item
        if item.id is None:
            item.id = uuid4()
        return item

    def add_status_history(self, item):
        self.statuses.append(item)
        return item

    def add_progress_history(self, item):
        self.progress.append(item)
        return item

    def status_history(self, work_id):
        return self.statuses

    def progress_history(self, work_id):
        return self.progress

    def list_milestones(self, work_id):
        return [self.milestone]

    def get_milestone(self, milestone_id, for_update=False):
        return self.milestone if milestone_id == self.milestone.id else None

    def add_milestone(self, milestone):
        self.milestone = milestone
        if milestone.id is None:
            milestone.id = uuid4()
        return milestone

    def get_document(self, document_id):
        return self.documents.get(document_id)

    def find_document_link(self, work_id, document_id):
        return self.document_links_by_key.get((work_id, document_id))

    def document_links(self, work_id):
        return [link for (w_id, _), link in self.document_links_by_key.items() if w_id == work_id]

    def add_document_link(self, link):
        self.document_links_by_key[(link.work_id, link.document_id)] = link
        return link

    def delete_document_link(self, link):
        self.document_links_by_key.pop((link.work_id, link.document_id), None)

    def get_task(self, task_id):
        return self.tasks.get(task_id)

    def find_task_link(self, work_id, task_id):
        return self.task_links_by_key.get((work_id, task_id))

    def task_links(self, work_id):
        return [link for (w_id, _), link in self.task_links_by_key.items() if w_id == work_id]

    def add_task_link(self, link):
        self.task_links_by_key[(link.work_id, link.task_id)] = link
        return link

    def delete_task_link(self, link):
        self.task_links_by_key.pop((link.work_id, link.task_id), None)


class FakeResolver:
    def __init__(self, grants=(), super_admin=False, fail=False):
        self.grants = grants
        self.admin = super_admin
        self.fail = fail

    def resolve(self, user_id):
        if self.fail:
            raise RuntimeError("fake resolver failure")
        return self.grants

    def is_super_admin(self, user_id):
        return self.admin


def test_create_schema_normalizes_and_validates_location_and_dates():
    with pytest.raises(ValueError):
        DevelopmentWorkCreate(
            title=" ", category="road", constituency_id=uuid4(),
        )
    with pytest.raises(ValueError):
        DevelopmentWorkCreate(
            title="Road", category="road", constituency_id=uuid4(),
            office_id=uuid4(),
        )
    with pytest.raises(ValueError):
        DevelopmentWorkCreate(
            title="Road", category="road", constituency_id=uuid4(),
            start_date=date(2027, 2, 1), expected_completion_date=date(2027, 1, 1),
        )
    payload = DevelopmentWorkCreate(
        title=" Road ", category=" Roads ", constituency_id=uuid4(),
        estimated_cost=Decimal("100.00"), approved_budget=Decimal("150.00"),
    )
    assert payload.title == "Road"
    assert payload.category == "Roads"
    # No unapproved rule caps approved budget to estimated cost.


def test_create_records_initial_planned_status_without_financial_audit_values():
    repo = FakeRepository()
    service = DevelopmentWorkService(repo)
    payload = DevelopmentWorkCreate(
        title="Rural road", category="Road", constituency_id=uuid4(),
        estimated_cost=Decimal("500000.00"), approved_budget=Decimal("550000.00"),
    )
    work = service.create(payload, uuid4())
    assert work.status == "planned"
    assert work.progress_percent == 0
    assert repo.statuses[0].to_status == "planned"


def test_work_status_transitions_are_restricted():
    repo = FakeRepository()
    service = DevelopmentWorkService(repo)
    with pytest.raises(HTTPException) as error:
        service.update(repo.work.id, DevelopmentWorkUpdate(status="closed"), uuid4())
    assert error.value.status_code == 409
    assert WORK_TRANSITIONS["completed"] == {"closed"}


def test_completion_requires_full_progress_and_actual_date():
    repo = FakeRepository()
    service = DevelopmentWorkService(repo)
    repo.work.status = "in_progress"
    with pytest.raises(HTTPException) as error:
        service.update(repo.work.id, DevelopmentWorkUpdate(status="completed"), uuid4())
    assert error.value.status_code == 422
    work, _, _, _ = service.update(
        repo.work.id,
        DevelopmentWorkUpdate(
            status="completed", progress_percent=100,
            actual_completion_date=date(2026, 9, 1),
        ),
        uuid4(),
    )
    assert work.status == "completed"
    assert repo.statuses[-1].to_status == "completed"
    assert repo.progress[-1].to_progress == 100


def test_progress_history_records_only_actual_progress_changes():
    repo = FakeRepository()
    service = DevelopmentWorkService(repo)
    service.update(repo.work.id, DevelopmentWorkUpdate(progress_percent=35), uuid4())
    assert len(repo.progress) == 1
    assert repo.progress[0].from_progress == 0
    assert repo.progress[0].to_progress == 35
    service.update(repo.work.id, DevelopmentWorkUpdate(description="updated"), uuid4())
    assert len(repo.progress) == 1


def test_milestone_completion_is_recorded_and_terminal_transitions_rejected():
    repo = FakeRepository()
    service = DevelopmentWorkService(repo)
    milestone, _ = service.update_milestone(
        repo.work.id, repo.milestone.id, WorkMilestoneUpdate(status="in_progress"),
    )
    milestone, _ = service.update_milestone(
        repo.work.id, milestone.id, WorkMilestoneUpdate(status="completed"),
    )
    assert milestone.completed_at is not None
    with pytest.raises(HTTPException) as error:
        service.update_milestone(repo.work.id, milestone.id, WorkMilestoneUpdate(status="pending"))
    assert error.value.status_code == 409


def test_work_record_is_exactly_scoped_and_resolver_failure_fails_closed():
    repo = FakeRepository()
    service = DevelopmentWorkService(repo)
    user = SimpleNamespace(id=uuid4())
    constituency = repo.work.constituency_id
    department = uuid4()
    repo.work.department_id = department
    matching = ScopeGrant(
        geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(constituency)),
        organization=OrganizationScope(OrganizationLevel.DEPARTMENT, str(department)),
    )
    work = service.get(repo.work.id)
    _require_work_scope(user, FakeResolver((matching,)), work)
    assert get_work(work.id, service, user, FakeResolver((matching,))) is work
    for grant in (
        ScopeGrant(
            geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(uuid4())),
            organization=matching.organization,
        ),
        ScopeGrant(
            geography=matching.geography,
            organization=OrganizationScope(OrganizationLevel.DEPARTMENT, str(uuid4())),
        ),
    ):
        with pytest.raises(HTTPException) as error:
            _require_work_scope(user, FakeResolver((grant,)), work)
        assert error.value.status_code == 403
    with pytest.raises(HTTPException) as error:
        _require_work_scope(user, FakeResolver(fail=True), work)
    assert error.value.status_code == 503


def test_district_and_state_scope_match_canonical_location_only():
    repo = FakeRepository()
    work = repo.work
    user = SimpleNamespace(id=uuid4())
    district_grant = ScopeGrant(
        geography=GeographyScope(GeographyLevel.DISTRICT, " Nashik "),
    )
    state_grant = ScopeGrant(
        geography=GeographyScope(GeographyLevel.STATE, " Maharashtra "),
    )
    # Location scope is canonical geography on Constituency, matched at the same level.
    _require_work_scope(user, FakeResolver((district_grant,)), work)
    _require_work_scope(user, FakeResolver((state_grant,)), work)
    wrong_state = ScopeGrant(geography=GeographyScope(GeographyLevel.STATE, "Gujarat"))
    with pytest.raises(HTTPException):
        _require_work_scope(user, FakeResolver((wrong_state,)), work)


def test_super_admin_bypass_uses_role_membership_resolver_only():
    repo = FakeRepository()
    work = repo.work
    user = SimpleNamespace(id=uuid4())
    _require_work_scope(user, FakeResolver(super_admin=True), work)


def test_document_link_is_idempotent_and_requires_matching_scope():
    repo = FakeRepository()
    service = DevelopmentWorkService(repo)
    work = repo.work
    document_id = uuid4()
    repo.documents[document_id] = SimpleNamespace(
        id=document_id, status="active", document_metadata={"access_scope": {
            "geography": {"level": "district", "identifier": "nashik"},
            "organization": None,
        }},
    )
    first = service.attach_document(work, document_id, uuid4())
    second = service.attach_document(work, document_id, uuid4())
    assert first is second
    assert len(repo.document_links_by_key) == 1
    repo.documents[document_id].document_metadata["access_scope"]["geography"]["identifier"] = "pune"
    with pytest.raises(HTTPException) as error:
        service.attach_document(work, document_id, uuid4())
    assert error.value.status_code == 403


def test_work_task_link_requires_exact_constituency_department_and_office():
    repo = FakeRepository()
    service = DevelopmentWorkService(repo)
    work = repo.work
    task_id = uuid4()
    repo.tasks[task_id] = SimpleNamespace(
        id=task_id, constituency_id=work.constituency_id,
        department_id=work.department_id, office_id=work.office_id,
    )
    first = service.attach_task(work, task_id, uuid4())
    assert service.attach_task(work, task_id, uuid4()) is first
    repo.tasks[task_id].constituency_id = uuid4()
    with pytest.raises(HTTPException) as error:
        service.attach_task(work, task_id, uuid4())
    assert error.value.status_code == 403


def test_model_definitions_match_the_module_schema_and_indexes():
    assert DevelopmentWork.__table__.schema == "development"
    assert DevelopmentWorkStatusHistory.__table__.schema == "development"
    assert DevelopmentWorkProgressHistory.__table__.schema == "development"
    assert DevelopmentWorkMilestone.__table__.schema == "development"
    assert DevelopmentWorkTask.__table__.schema == "development"
    assert "ix_development_works_scope_status_due" in {
        index.name for index in DevelopmentWork.__table__.indexes
    }
