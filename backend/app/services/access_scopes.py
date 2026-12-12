import json
from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException

from app.core.access_scope import GeographyLevel
from app.models import UserScopeAssignment
from app.repositories.access_scopes import AccessScopeRepository


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class AccessScopeService:
    def __init__(self, repository: AccessScopeRepository):
        self.repository = repository

    def list_for_user(self, user_id: UUID, include_inactive: bool = False):
        if self.repository.get_user(user_id) is None:
            raise HTTPException(status_code=404, detail="User not found")
        return self.repository.list_for_user(user_id, include_inactive)

    def grant(self, user_id: UUID, payload, actor_id: UUID):
        user = self.repository.get_user(user_id)
        if user is None or not user.is_active:
            raise HTTPException(status_code=404, detail="Active user not found")
        if payload.expires_at <= _utc_now():
            raise HTTPException(status_code=422, detail="Assignment expiry must be in the future")

        geography_level = payload.geography_level
        constituency_id = None
        geography_name = None
        if geography_level == "constituency":
            constituency = self.repository.get_active_constituency(payload.constituency_id)
            if constituency is None:
                raise HTTPException(status_code=422, detail="Active constituency not found")
            constituency_id = constituency.id
            geography_key = str(constituency.id)
        elif geography_level in {"district", "state"}:
            level = GeographyLevel(geography_level)
            geography_name = self.repository.canonical_geography_name(
                level,
                payload.geography_name,
            )
            if geography_name is None:
                raise HTTPException(status_code=422, detail="Geographic scope does not exist")
            geography_key = geography_name.strip().casefold()
        else:
            geography_key = None

        organization_level = payload.organization_level
        department_id = None
        office_id = None
        if organization_level == "department":
            department = self.repository.get_active_department(payload.department_id)
            if department is None:
                raise HTTPException(status_code=422, detail="Active department not found")
            department_id = department.id
            organization_key = str(department.id)
        elif organization_level == "office":
            office = self.repository.get_active_office(payload.office_id)
            if office is None:
                raise HTTPException(status_code=422, detail="Active office not found")
            office_id = office.id
            organization_key = str(office.id)
        else:
            organization_key = None

        scope_key = json.dumps(
            [geography_level, geography_key, organization_level, organization_key],
            separators=(",", ":"),
        )
        if self.repository.get_by_scope_key(user_id, scope_key) is not None:
            raise HTTPException(status_code=409, detail="An active assignment already exists")

        assignment = UserScopeAssignment(
            user_id=user_id,
            geography_level=geography_level,
            constituency_id=constituency_id,
            geography_name=geography_name,
            organization_level=organization_level,
            department_id=department_id,
            office_id=office_id,
            scope_key=scope_key,
            reason=payload.reason,
            granted_by_id=actor_id,
            expires_at=payload.expires_at,
        )
        return self.repository.add(assignment)

    def update_expiry(self, assignment_id: UUID, expires_at: datetime, actor_id: UUID):
        assignment = self.repository.get_for_update(assignment_id)
        if assignment is None or assignment.revoked_at is not None:
            raise HTTPException(status_code=404, detail="Active assignment not found")
        if expires_at.tzinfo is None or expires_at.utcoffset() is None:
            raise HTTPException(status_code=422, detail="Assignment expiry must include a timezone")
        if expires_at <= _utc_now():
            raise HTTPException(status_code=422, detail="Assignment expiry must be in the future")
        assignment.expires_at = expires_at
        assignment.updated_by_id = actor_id
        assignment.updated_at = _utc_now()
        self.repository.flush()
        return assignment

    def revoke(self, assignment_id: UUID, actor_id: UUID):
        assignment = self.repository.get_for_update(assignment_id)
        if assignment is None or assignment.revoked_at is not None:
            raise HTTPException(status_code=404, detail="Active assignment not found")
        assignment.revoked_at = _utc_now()
        assignment.revoked_by_id = actor_id
        assignment.updated_by_id = actor_id
        assignment.updated_at = _utc_now()
        self.repository.flush()
        return assignment
