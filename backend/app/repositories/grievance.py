from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.models import Constituency, ConstituencyArea, Department, Grievance, User
from app.core.access_scope import GeographyLevel, OrganizationLevel


class GrievanceRepository:
    def __init__(self, db: Session):
        self.db = db

    def list(self, constituency_id=None, status=None, limit=50, offset=0):
        statement = select(Grievance)
        if constituency_id is not None:
            statement = statement.where(Grievance.constituency_id == constituency_id)
        if status is not None:
            statement = statement.where(Grievance.status == status)
        statement = statement.order_by(Grievance.created_at.desc(), Grievance.id).limit(limit).offset(offset)
        return list(self.db.scalars(statement).all())

    def list_for_super_admin(self, user_id, constituency_id=None, status=None, limit=50, offset=0):
        """Apply admin geography bypass while retaining per-record assignment narrowing."""
        statement = select(Grievance).where(
            or_(Grievance.assigned_to_id.is_(None), Grievance.assigned_to_id == user_id)
        )
        if constituency_id is not None:
            statement = statement.where(Grievance.constituency_id == constituency_id)
        if status is not None:
            statement = statement.where(Grievance.status == status)
        statement = statement.order_by(Grievance.created_at.desc(), Grievance.id).limit(limit).offset(offset)
        return list(self.db.scalars(statement).all())

    def list_scoped(self, grants, user_id, constituency_id=None, status=None, limit=50, offset=0):
        """Filter before pagination using exact assignment tuples."""
        predicates = []
        for grant in grants:
            geography = grant.geography
            if geography is None:
                continue
            if geography.level is GeographyLevel.CONSTITUENCY:
                try:
                    geo_clause = Grievance.constituency_id == UUID(geography.identifier)
                except ValueError:
                    continue
            elif geography.level is GeographyLevel.DISTRICT:
                geo_clause = Grievance.constituency_id.in_(
                    select(Constituency.id).where(
                        Constituency.is_active.is_(True),
                        Constituency.district.is_not(None),
                        func.lower(func.trim(Constituency.district)) == geography.identifier,
                    )
                )
            elif geography.level is GeographyLevel.STATE:
                geo_clause = Grievance.constituency_id.in_(
                    select(Constituency.id).where(
                        Constituency.is_active.is_(True),
                        func.lower(func.trim(Constituency.state)) == geography.identifier,
                    )
                )
            else:
                continue

            organization = grant.organization
            if organization is None:
                org_clause = Grievance.department_id.is_(None)
            elif organization.level is OrganizationLevel.DEPARTMENT:
                try:
                    org_clause = Grievance.department_id == UUID(organization.identifier)
                except ValueError:
                    continue
            else:
                # Grievance records do not carry a department-office relation.
                continue
            clauses = [geo_clause, org_clause]
            if grant.record_ids:
                try:
                    clauses.append(Grievance.id.in_([UUID(value) for value in grant.record_ids]))
                except ValueError:
                    continue
            predicates.append(and_(*clauses))

        if not predicates:
            return None
        statement = select(Grievance).where(or_(*predicates))
        if constituency_id is not None:
            statement = statement.where(Grievance.constituency_id == constituency_id)
        if status is not None:
            statement = statement.where(Grievance.status == status)
        statement = statement.where(or_(Grievance.assigned_to_id.is_(None), Grievance.assigned_to_id == user_id))
        statement = statement.order_by(Grievance.created_at.desc(), Grievance.id).limit(limit).offset(offset)
        return list(self.db.scalars(statement).all())

    def get(self, grievance_id):
        return self.db.get(Grievance, grievance_id)

    def get_for_update(self, grievance_id):
        statement = (
            select(Grievance)
            .where(Grievance.id == grievance_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self.db.scalar(statement)

    def add(self, grievance):
        self.db.add(grievance)
        self.db.flush()
        return grievance

    def flush(self):
        self.db.flush()

    def get_constituency(self, constituency_id):
        return self.db.get(Constituency, constituency_id)

    def get_area(self, area_id):
        return self.db.get(ConstituencyArea, area_id)

    def get_department(self, department_id):
        return self.db.get(Department, department_id)

    def get_user(self, user_id):
        return self.db.get(User, user_id)
