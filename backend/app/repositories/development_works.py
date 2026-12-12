from datetime import date
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.access_scope import GeographyLevel, OrganizationLevel, ScopeGrant
from app.models import (
    Constituency, ConstituencyArea, Department, DepartmentOffice, DevelopmentWork,
    DevelopmentWorkDocument, DevelopmentWorkMilestone, DevelopmentWorkProgressHistory,
    DevelopmentWorkStatusHistory, Document, User,
    OfficeTask, DevelopmentWorkTask,
)


class DevelopmentWorkRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, work_id: UUID, for_update: bool = False):
        statement = select(DevelopmentWork).where(DevelopmentWork.id == work_id)
        if for_update:
            statement = statement.with_for_update()
        return self.db.scalar(statement)

    def list(self, grants: tuple[ScopeGrant, ...], *, super_admin: bool,
             status: str | None = None, category: str | None = None,
             constituency_id: UUID | None = None, department_id: UUID | None = None,
             district: str | None = None, state: str | None = None,
             financial_year: str | None = None, search: str | None = None,
             delayed_at: date | None = None, limit: int = 50, offset: int = 0):
        statement = select(DevelopmentWork)
        if not super_admin:
            predicates = []
            for grant in grants:
                geography = grant.geography
                if geography is None:
                    continue
                if geography.level is GeographyLevel.CONSTITUENCY:
                    try:
                        geo_predicate = DevelopmentWork.constituency_id == UUID(geography.identifier)
                    except ValueError:
                        continue
                elif geography.level is GeographyLevel.DISTRICT:
                    geo_predicate = DevelopmentWork.constituency_id.in_(
                        select(Constituency.id).where(
                            Constituency.is_active.is_(True),
                            func.lower(func.trim(Constituency.district)) == geography.identifier,
                        )
                    )
                elif geography.level is GeographyLevel.STATE:
                    geo_predicate = DevelopmentWork.constituency_id.in_(
                        select(Constituency.id).where(
                            Constituency.is_active.is_(True),
                            func.lower(func.trim(Constituency.state)) == geography.identifier,
                        )
                    )
                else:
                    continue

                organization = grant.organization
                if organization is None:
                    org_predicate = and_(DevelopmentWork.department_id.is_(None), DevelopmentWork.office_id.is_(None))
                elif organization.level is OrganizationLevel.DEPARTMENT:
                    try:
                        org_predicate = and_(DevelopmentWork.department_id == UUID(organization.identifier), DevelopmentWork.office_id.is_(None))
                    except ValueError:
                        continue
                elif organization.level is OrganizationLevel.OFFICE:
                    try:
                        org_predicate = DevelopmentWork.office_id == UUID(organization.identifier)
                    except ValueError:
                        continue
                else:
                    continue

                tuple_predicate = and_(geo_predicate, org_predicate)
                if grant.record_ids:
                    try:
                        tuple_predicate = and_(tuple_predicate, DevelopmentWork.id.in_([UUID(value) for value in grant.record_ids]))
                    except ValueError:
                        continue
                predicates.append(tuple_predicate)
            if not predicates:
                return []
            statement = statement.where(or_(*predicates))
        if status:
            statement = statement.where(DevelopmentWork.status == status)
        if category:
            statement = statement.where(func.lower(DevelopmentWork.category) == category.casefold())
        if constituency_id:
            statement = statement.where(DevelopmentWork.constituency_id == constituency_id)
        if department_id:
            statement = statement.where(DevelopmentWork.department_id == department_id)
        if district:
            statement = statement.where(DevelopmentWork.constituency_id.in_(
                select(Constituency.id).where(func.lower(func.trim(Constituency.district)) == district.strip().casefold())
            ))
        if state:
            statement = statement.where(DevelopmentWork.constituency_id.in_(
                select(Constituency.id).where(func.lower(func.trim(Constituency.state)) == state.strip().casefold())
            ))
        if financial_year:
            statement = statement.where(DevelopmentWork.financial_year == financial_year)
        if search:
            pattern = f"%{search.strip()}%"
            statement = statement.where(or_(DevelopmentWork.title.ilike(pattern), DevelopmentWork.description.ilike(pattern), DevelopmentWork.location_description.ilike(pattern)))
        if delayed_at:
            statement = statement.where(
                DevelopmentWork.expected_completion_date < delayed_at,
                DevelopmentWork.status.not_in(("completed", "closed", "cancelled")),
            )
        statement = statement.order_by(DevelopmentWork.expected_completion_date.asc().nulls_last(), DevelopmentWork.created_at.desc(), DevelopmentWork.id).limit(limit).offset(offset)
        return list(self.db.scalars(statement).all())

    def validate_references(self, payload):
        constituency = self.db.get(Constituency, payload.constituency_id)
        if constituency is None or not constituency.is_active:
            return False, "constituency"
        if payload.area_id:
            area = self.db.get(ConstituencyArea, payload.area_id)
            if area is None or not area.is_active or area.constituency_id != payload.constituency_id:
                return False, "area"
        if payload.department_id:
            department = self.db.get(Department, payload.department_id)
            if department is None or not department.is_active:
                return False, "department"
        if payload.office_id:
            office = self.db.get(DepartmentOffice, payload.office_id)
            if (office is None or not office.is_active or office.department_id != payload.department_id
                    or office.constituency_id != payload.constituency_id
                    or (payload.area_id is not None and office.area_id not in (None, payload.area_id))):
                return False, "office"
        if payload.start_date and payload.expected_completion_date and payload.expected_completion_date < payload.start_date:
            return False, "dates"
        if getattr(payload, "actual_completion_date", None) and payload.start_date and payload.actual_completion_date < payload.start_date:
            return False, "dates"
        return True, None

    def get_constituency(self, constituency_id: UUID):
        return self.db.get(Constituency, constituency_id)

    def get_user(self, user_id: UUID):
        return self.db.get(User, user_id)

    def get_task(self, task_id: UUID):
        return self.db.get(OfficeTask, task_id)

    def add(self, item):
        self.db.add(item)
        self.db.flush()
        return item

    def add_status_history(self, item):
        self.db.add(item)
        self.db.flush()
        return item

    def add_progress_history(self, item):
        self.db.add(item)
        self.db.flush()
        return item

    def status_history(self, work_id):
        return list(self.db.scalars(select(DevelopmentWorkStatusHistory).where(
            DevelopmentWorkStatusHistory.work_id == work_id
        ).order_by(DevelopmentWorkStatusHistory.created_at, DevelopmentWorkStatusHistory.id)).all())

    def progress_history(self, work_id):
        return list(self.db.scalars(select(DevelopmentWorkProgressHistory).where(
            DevelopmentWorkProgressHistory.work_id == work_id
        ).order_by(DevelopmentWorkProgressHistory.created_at, DevelopmentWorkProgressHistory.id)).all())

    def list_milestones(self, work_id):
        return list(self.db.scalars(select(DevelopmentWorkMilestone).where(
            DevelopmentWorkMilestone.work_id == work_id
        ).order_by(DevelopmentWorkMilestone.due_date.asc().nulls_last(), DevelopmentWorkMilestone.created_at)).all())

    def get_milestone(self, milestone_id, for_update=False):
        statement = select(DevelopmentWorkMilestone).where(DevelopmentWorkMilestone.id == milestone_id)
        if for_update:
            statement = statement.with_for_update()
        return self.db.scalar(statement)

    def add_milestone(self, milestone):
        self.db.add(milestone)
        self.db.flush()
        return milestone

    def get_document(self, document_id):
        return self.db.get(Document, document_id)

    def find_document_link(self, work_id, document_id):
        return self.db.scalar(select(DevelopmentWorkDocument).where(
            DevelopmentWorkDocument.work_id == work_id,
            DevelopmentWorkDocument.document_id == document_id,
        ))

    def document_links(self, work_id):
        return list(self.db.scalars(select(DevelopmentWorkDocument).where(
            DevelopmentWorkDocument.work_id == work_id
        ).order_by(DevelopmentWorkDocument.created_at)).all())

    def add_document_link(self, link):
        self.db.add(link)
        self.db.flush()
        return link

    def delete_document_link(self, link):
        self.db.delete(link)
        self.db.flush()

    def find_task_link(self, work_id, task_id):
        return self.db.scalar(select(DevelopmentWorkTask).where(
            DevelopmentWorkTask.work_id == work_id,
            DevelopmentWorkTask.task_id == task_id,
        ))

    def task_links(self, work_id):
        return list(self.db.scalars(select(DevelopmentWorkTask).where(
            DevelopmentWorkTask.work_id == work_id
        ).order_by(DevelopmentWorkTask.created_at)).all())

    def add_task_link(self, link):
        self.db.add(link)
        self.db.flush()
        return link

    def delete_task_link(self, link):
        self.db.delete(link)
        self.db.flush()
