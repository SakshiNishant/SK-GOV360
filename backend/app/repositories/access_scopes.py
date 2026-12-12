from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.access_scope import (
    GeographyLevel,
    GeographyScope,
    OrganizationLevel,
    OrganizationScope,
    ScopeGrant,
    ScopeGrantResolver,
)
from app.models import (
    Constituency,
    Department,
    DepartmentOffice,
    Grievance,
    User,
    UserScopeAssignment,
)
from app.services.permissions import user_is_super_admin


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class AccessScopeRepository(ScopeGrantResolver):
    """Persistent grant resolver and assignment repository."""

    def __init__(self, db: Session):
        self.db = db

    def is_super_admin(self, user_id: UUID) -> bool:
        """Use authoritative role membership, never the user boolean flag."""
        try:
            return user_is_super_admin(self.db, user_id)
        except SQLAlchemyError:
            return False

    def resolve(self, user_id: UUID) -> tuple[ScopeGrant, ...] | None:
        """Return active, explicit grant tuples; unavailable storage denies access."""
        try:
            statement = select(UserScopeAssignment).where(
                UserScopeAssignment.user_id == user_id,
                UserScopeAssignment.revoked_at.is_(None),
                UserScopeAssignment.expires_at > _utc_now(),
            )
            rows = self.db.scalars(statement).all()
        except SQLAlchemyError:
            return None

        grants = []
        for row in rows:
            geography = None
            if row.geography_level == GeographyLevel.CONSTITUENCY.value:
                geography = GeographyScope(
                    GeographyLevel.CONSTITUENCY,
                    str(row.constituency_id),
                )
            elif row.geography_level in {
                GeographyLevel.DISTRICT.value,
                GeographyLevel.STATE.value,
            }:
                geography = GeographyScope(
                    GeographyLevel(row.geography_level),
                    self._normalize_name(row.geography_name),
                )

            organization = None
            if row.organization_level == OrganizationLevel.DEPARTMENT.value:
                organization = OrganizationScope(
                    OrganizationLevel.DEPARTMENT,
                    str(row.department_id),
                )
            elif row.organization_level == OrganizationLevel.OFFICE.value:
                organization = OrganizationScope(
                    OrganizationLevel.OFFICE,
                    str(row.office_id),
                )

            grants.append(ScopeGrant(geography=geography, organization=organization))

        return tuple(grants)

    def is_record_assigned(
        self,
        user_id: UUID,
        resource_type: str,
        record_id: UUID,
    ) -> bool | None:
        """Reuse existing grievance assignment; unsupported types deny safely."""
        if resource_type != "grievance":
            return None
        try:
            return self.db.scalar(
                select(Grievance.id).where(
                    Grievance.id == record_id,
                    Grievance.assigned_to_id == user_id,
                )
            ) is not None
        except SQLAlchemyError:
            return None

    @staticmethod
    def _normalize_name(value: str | None) -> str:
        return (value or "").strip().casefold()

    def get_user(self, user_id: UUID) -> User | None:
        return self.db.get(User, user_id)

    def get_active_constituency(self, constituency_id: UUID) -> Constituency | None:
        return self.db.scalar(
            select(Constituency).where(
                Constituency.id == constituency_id,
                Constituency.is_active.is_(True),
            )
        )

    def canonical_geography_name(self, level: GeographyLevel, name: str) -> str | None:
        normalized = name.strip().casefold()
        if not normalized:
            return None
        column = {
            GeographyLevel.DISTRICT: Constituency.district,
            GeographyLevel.STATE: Constituency.state,
        }.get(level)
        if column is None:
            return None
        return self.db.scalar(
            select(func.min(func.trim(column))).where(
                func.lower(func.trim(column)) == normalized,
                Constituency.is_active.is_(True),
            )
        )

    def get_active_department(self, department_id: UUID) -> Department | None:
        return self.db.scalar(
            select(Department).where(
                Department.id == department_id,
                Department.is_active.is_(True),
            )
        )

    def get_active_office(self, office_id: UUID) -> DepartmentOffice | None:
        return self.db.scalar(
            select(DepartmentOffice).where(
                DepartmentOffice.id == office_id,
                DepartmentOffice.is_active.is_(True),
            )
        )

    def get_by_scope_key(self, user_id: UUID, scope_key: str) -> UserScopeAssignment | None:
        return self.db.scalar(
            select(UserScopeAssignment).where(
                UserScopeAssignment.user_id == user_id,
                UserScopeAssignment.scope_key == scope_key,
                UserScopeAssignment.revoked_at.is_(None),
            )
        )

    def add(self, assignment: UserScopeAssignment) -> UserScopeAssignment:
        self.db.add(assignment)
        self.db.flush()
        return assignment

    def flush(self) -> None:
        self.db.flush()

    def get(self, assignment_id: UUID) -> UserScopeAssignment | None:
        return self.db.get(UserScopeAssignment, assignment_id)

    def get_for_update(self, assignment_id: UUID) -> UserScopeAssignment | None:
        statement = (
            select(UserScopeAssignment)
            .where(UserScopeAssignment.id == assignment_id)
            .with_for_update()
        )
        return self.db.scalar(statement)

    def list_for_user(
        self,
        user_id: UUID,
        include_inactive: bool = False,
    ) -> list[UserScopeAssignment]:
        statement = select(UserScopeAssignment).where(
            UserScopeAssignment.user_id == user_id
        )
        if not include_inactive:
            statement = statement.where(
                UserScopeAssignment.revoked_at.is_(None),
                UserScopeAssignment.expires_at > _utc_now(),
            )
        return list(
            self.db.scalars(
                statement.order_by(UserScopeAssignment.created_at, UserScopeAssignment.id)
            ).all()
        )
