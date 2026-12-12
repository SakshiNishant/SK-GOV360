from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError

from app.core.access_scope import (
    DataClassification,
    GeographyLevel,
    GeographyScope,
    OrganizationLevel,
    OrganizationScope,
    ScopeRequirement,
    ScopeGrant,
    access_is_allowed_for_user,
)
from app.models import UserScopeAssignment
from app.repositories.access_scopes import AccessScopeRepository
from app.schemas.access_scope import ScopeAssignmentCreate
from app.services.access_scopes import AccessScopeService


class FakeRepository:
    def __init__(self):
        self.user = SimpleNamespace(id=uuid4(), is_active=True)
        self.other_user = SimpleNamespace(id=uuid4(), is_active=True)
        self.constituency = SimpleNamespace(id=uuid4())
        self.department = SimpleNamespace(id=uuid4())
        self.office = SimpleNamespace(id=uuid4())
        self.assignments = []
        self.list_user_ids = []

    def get_user(self, user_id):
        return next((user for user in (self.user, self.other_user) if user_id == user.id), None)

    def get_active_constituency(self, constituency_id):
        return self.constituency if constituency_id == self.constituency.id else None

    def canonical_geography_name(self, level, name):
        expected = "Nashik" if level is GeographyLevel.DISTRICT else "Maharashtra"
        return expected if name.strip().casefold() == expected.casefold() else None

    def get_active_department(self, department_id):
        return self.department if department_id == self.department.id else None

    def get_active_office(self, office_id):
        return self.office if office_id == self.office.id else None

    def get_by_scope_key(self, user_id, scope_key):
        return next(
            (a for a in self.assignments if a.user_id == user_id and a.scope_key == scope_key and a.revoked_at is None),
            None,
        )

    def add(self, assignment):
        assignment.id = uuid4()
        assignment.created_at = datetime.now(timezone.utc)
        assignment.updated_at = assignment.created_at
        assignment.revoked_at = None
        self.assignments.append(assignment)
        return assignment

    def get(self, assignment_id):
        return next((a for a in self.assignments if a.id == assignment_id), None)

    def get_for_update(self, assignment_id):
        return self.get(assignment_id)

    def flush(self):
        return None

    def list_for_user(self, user_id, include_inactive=False):
        self.list_user_ids.append(user_id)
        return [
            a for a in self.assignments
            if a.user_id == user_id
            and (include_inactive or (a.revoked_at is None and (a.expires_at is None or a.expires_at > datetime.now(timezone.utc))))
        ]


def _payload(repo, **overrides):
    values = {
        "geography_level": "constituency",
        "constituency_id": repo.constituency.id,
        "expires_at": datetime.now(timezone.utc) + timedelta(days=2),
        "reason": "Assigned constituency coverage",
    }
    values.update(overrides)
    return ScopeAssignmentCreate(**values)


def test_grant_creates_explicit_persistent_scope_assignment():
    repository = FakeRepository()
    service = AccessScopeService(repository)

    assignment = service.grant(
        repository.user.id,
        _payload(repository),
        actor_id=uuid4(),
    )

    assert assignment.user_id == repository.user.id
    assert assignment.constituency_id == repository.constituency.id
    assert assignment.geography_level == "constituency"
    assert assignment.granted_by_id is not None
    assert assignment.expires_at > datetime.now(timezone.utc)


def test_grant_supports_multiple_explicit_non_inherited_scopes():
    repository = FakeRepository()
    service = AccessScopeService(repository)

    constituency = service.grant(repository.user.id, _payload(repository), uuid4())
    department = service.grant(
        repository.user.id,
        _payload(
            repository,
            geography_level=None,
            constituency_id=None,
            organization_level="department",
            department_id=repository.department.id,
        ),
        uuid4(),
    )

    assert constituency.id != department.id
    assert len(repository.assignments) == 2


def test_grant_accepts_only_existing_district_and_state_values():
    repository = FakeRepository()
    service = AccessScopeService(repository)

    district = service.grant(
        repository.user.id,
        _payload(repository, geography_level="district", constituency_id=None, geography_name="nashik"),
        uuid4(),
    )
    state = service.grant(
        repository.user.id,
        _payload(repository, geography_level="state", constituency_id=None, geography_name="maharashtra"),
        uuid4(),
    )

    assert district.geography_name == "Nashik"
    assert state.geography_name == "Maharashtra"


def test_unknown_geographic_and_inactive_organizational_scopes_are_denied():
    repository = FakeRepository()
    service = AccessScopeService(repository)

    with pytest.raises(HTTPException) as exc:
        service.grant(
            repository.user.id,
            _payload(repository, geography_level="district", constituency_id=None, geography_name="unknown"),
            uuid4(),
        )
    assert exc.value.status_code == 422

    with pytest.raises(HTTPException) as exc:
        service.grant(
            repository.user.id,
            _payload(
                repository,
                geography_level=None,
                constituency_id=None,
                organization_level="office",
                office_id=uuid4(),
            ),
            uuid4(),
        )
    assert exc.value.status_code == 422


def test_expired_grants_are_not_returned_by_resolver():
    user_id = uuid4()
    active = UserScopeAssignment(
        user_id=user_id,
        geography_level="constituency",
        constituency_id=uuid4(),
        scope_key="active",
        reason="active grant",
        granted_by_id=uuid4(),
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        revoked_at=None,
    )
    expired = UserScopeAssignment(
        user_id=user_id,
        geography_level="district",
        geography_name="Nashik",
        scope_key="expired",
        reason="expired grant",
        granted_by_id=uuid4(),
        expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
        revoked_at=None,
    )

    class Scalars:
        def all(self):
            return [active]

    class FakeDB:
        def scalars(self, statement):
            self.statement = statement
            return Scalars()

    db = FakeDB()
    grants = AccessScopeRepository(db).resolve(user_id)

    assert len(grants) == 1
    assert grants[0].geography == GeographyScope(
        GeographyLevel.CONSTITUENCY,
        str(active.constituency_id),
    )
    assert "expires_at" in str(db.statement)
    assert expired not in grants


def test_revocation_and_expiry_update_are_auditable_state_transitions():
    repository = FakeRepository()
    service = AccessScopeService(repository)
    actor_id = uuid4()
    assignment = service.grant(repository.user.id, _payload(repository), actor_id)

    new_expiry = datetime.now(timezone.utc) + timedelta(days=5)
    service.update_expiry(assignment.id, new_expiry, actor_id)
    assert assignment.expires_at == new_expiry
    assert assignment.updated_by_id == actor_id

    service.revoke(assignment.id, actor_id)
    assert assignment.revoked_at is not None
    assert assignment.revoked_by_id == actor_id

    with pytest.raises(HTTPException) as exc:
        service.revoke(assignment.id, actor_id)
    assert exc.value.status_code == 404


def test_access_scope_list_isolated_to_requested_user():
    repository = FakeRepository()
    service = AccessScopeService(repository)
    first = service.grant(repository.user.id, _payload(repository), uuid4())
    second = service.grant(repository.other_user.id, _payload(repository), uuid4())

    assert service.list_for_user(repository.user.id) == [first]
    assert repository.list_user_ids == [repository.user.id]
    assert second not in service.list_for_user(repository.user.id)


def test_scope_resolver_filters_expired_revoked_and_other_user_grants():
    requested_user = uuid4()
    other_user = uuid4()
    now = datetime.now(timezone.utc)

    def assignment(user_id, identifier, expires_at, revoked_at=None):
        return UserScopeAssignment(
            user_id=user_id,
            geography_level="constituency",
            constituency_id=uuid4(),
            scope_key=identifier,
            reason="test assignment",
            granted_by_id=uuid4(),
            expires_at=expires_at,
            revoked_at=revoked_at,
        )

    expected = assignment(requested_user, "expected", now + timedelta(hours=1))
    rows = [
        expected,
        assignment(requested_user, "expired", now - timedelta(hours=1)),
        assignment(requested_user, "revoked", now + timedelta(hours=1), now),
        assignment(other_user, "other-user", now + timedelta(hours=1)),
    ]

    class Scalars:
        def __init__(self, values):
            self.values = values

        def all(self):
            return self.values

    class FakeDB:
        def scalars(self, statement):
            self.statement = statement
            now = datetime.now(timezone.utc)
            matching = [
                row for row in rows
                if row.user_id == requested_user
                and row.revoked_at is None
                and row.expires_at > now
            ]
            return Scalars(matching)

    db = FakeDB()
    grants = AccessScopeRepository(db).resolve(requested_user)
    sql = str(db.statement)

    assert len(grants) == 1
    assert grants[0].geography.identifier == str(expected.constituency_id).casefold()
    assert "user_scope_assignments.user_id" in sql
    assert "user_scope_assignments.revoked_at" in sql
    assert "user_scope_assignments.expires_at" in sql


def test_persistent_resolver_failure_returns_unavailable_and_denies():
    class FailedDB:
        def scalars(self, statement):
            raise SQLAlchemyError("offline database")

    repository = AccessScopeRepository(FailedDB())
    grants = repository.resolve(uuid4())
    assert grants is None

    allowed = access_is_allowed_for_user(
        user_id=uuid4(),
        resolver=repository,
        rbac_permission_granted=True,
        classification=DataClassification.GENERAL_OPERATIONAL,
        classification_permissions=frozenset(),
        requirement=ScopeRequirement(
            geography=GeographyScope(GeographyLevel.CONSTITUENCY, "nandgaon")
        ),
    )
    assert not allowed


def test_existing_grievance_assignment_narrows_but_never_expands_scope():
    user_id = uuid4()
    case_id = uuid4()
    constituency = GeographyScope(GeographyLevel.CONSTITUENCY, "nandgaon")

    class Resolver:
        def __init__(self, assigned):
            self.assigned = assigned

        def resolve(self, resolved_user_id):
            return (ScopeGrant(geography=constituency),)

        def is_record_assigned(self, resolved_user_id, resource_type, record_id):
            assert resolved_user_id == user_id
            assert resource_type == "grievance"
            assert record_id == case_id
            return self.assigned

    in_scope = ScopeRequirement(
        geography=constituency,
        record_id=str(case_id),
        record_assignment_required=True,
    )
    out_of_scope = ScopeRequirement(
        geography=GeographyScope(GeographyLevel.DISTRICT, "nashik"),
        record_id=str(case_id),
        record_assignment_required=True,
    )

    assert access_is_allowed_for_user(
        user_id=user_id,
        resolver=Resolver(True),
        rbac_permission_granted=True,
        classification=DataClassification.GENERAL_OPERATIONAL,
        classification_permissions=frozenset(),
        requirement=in_scope,
        resource_type="grievance",
    )
    assert not access_is_allowed_for_user(
        user_id=user_id,
        resolver=Resolver(False),
        rbac_permission_granted=True,
        classification=DataClassification.GENERAL_OPERATIONAL,
        classification_permissions=frozenset(),
        requirement=in_scope,
        resource_type="grievance",
    )
    assert not access_is_allowed_for_user(
        user_id=user_id,
        resolver=Resolver(True),
        rbac_permission_granted=True,
        classification=DataClassification.GENERAL_OPERATIONAL,
        classification_permissions=frozenset(),
        requirement=out_of_scope,
        resource_type="grievance",
    )


def test_persistent_resolver_is_intersected_with_rbac_and_classification():
    user_id = uuid4()
    grant = ScopeGrant(
        geography=GeographyScope(GeographyLevel.CONSTITUENCY, "nandgaon")
    )

    class Resolver:
        def resolve(self, requested_user_id):
            assert requested_user_id == user_id
            return (grant,)

    requirement = ScopeRequirement(
        geography=GeographyScope(GeographyLevel.CONSTITUENCY, "nandgaon")
    )
    assert access_is_allowed_for_user(
        user_id=user_id,
        resolver=Resolver(),
        rbac_permission_granted=True,
        classification=DataClassification.GENERAL_OPERATIONAL,
        classification_permissions=frozenset(),
        requirement=requirement,
    )
    assert not access_is_allowed_for_user(
        user_id=user_id,
        resolver=Resolver(),
        rbac_permission_granted=False,
        classification=DataClassification.GENERAL_OPERATIONAL,
        classification_permissions=frozenset(),
        requirement=requirement,
    )


def test_resolver_failure_fails_closed():
    class FailedResolver:
        def resolve(self, user_id):
            raise RuntimeError("scope source unavailable")

    assert not access_is_allowed_for_user(
        user_id=uuid4(),
        resolver=FailedResolver(),
        rbac_permission_granted=True,
        classification=DataClassification.GENERAL_OPERATIONAL,
        classification_permissions=frozenset(),
        requirement=ScopeRequirement(
            geography=GeographyScope(GeographyLevel.CONSTITUENCY, "nandgaon")
        ),
    )
