from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.core.access_scope import GeographyLevel, OrganizationLevel, ScopeGrant
from app.models import Constituency, ConstituencyArea, Department, DepartmentOffice, Document, Grievance, OfficeTask, OfficeTaskAssignmentHistory, OfficeTaskDocument, OfficeTaskFollowUp, OfficeTaskGrievanceLink, OfficeTaskStatusHistory, User


class OfficeTaskRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, task_id: UUID, *, for_update: bool = False):
        statement = select(OfficeTask).where(OfficeTask.id == task_id)
        if for_update:
            statement = statement.with_for_update()
        return self.db.scalar(statement)

    def list(self, grants: tuple[ScopeGrant, ...], *, user_id: UUID, super_admin: bool,
             status: str | None = None, priority: str | None = None,
             constituency_id: UUID | None = None, department_id: UUID | None = None,
             assigned_to_id: UUID | None = None, search: str | None = None,
             overdue_at: datetime | None = None, limit: int = 50, offset: int = 0):
        statement = select(OfficeTask)
        if not super_admin:
            predicates = []
            for grant in grants:
                if grant.geography is None or grant.geography.level is not GeographyLevel.CONSTITUENCY:
                    continue
                try:
                    geo_id = UUID(grant.geography.identifier)
                except ValueError:
                    continue
                organization = grant.organization
                if organization is None:
                    org_clause = and_(OfficeTask.department_id.is_(None), OfficeTask.office_id.is_(None))
                elif organization.level is OrganizationLevel.DEPARTMENT:
                    try:
                        org_clause = and_(OfficeTask.department_id == UUID(organization.identifier), OfficeTask.office_id.is_(None))
                    except ValueError:
                        continue
                elif organization.level is OrganizationLevel.OFFICE:
                    try:
                        org_clause = OfficeTask.office_id == UUID(organization.identifier)
                    except ValueError:
                        continue
                else:
                    continue
                tuple_clause = and_(OfficeTask.constituency_id == geo_id, org_clause)
                if grant.record_ids:
                    try:
                        tuple_clause = and_(tuple_clause, OfficeTask.id.in_([UUID(value) for value in grant.record_ids]))
                    except ValueError:
                        continue
                predicates.append(tuple_clause)
            if not predicates:
                return []
            statement = statement.where(or_(*predicates))
        if status:
            statement = statement.where(OfficeTask.status == status)
        if priority:
            statement = statement.where(OfficeTask.priority == priority)
        if constituency_id:
            statement = statement.where(OfficeTask.constituency_id == constituency_id)
        if department_id:
            statement = statement.where(OfficeTask.department_id == department_id)
        if assigned_to_id:
            statement = statement.where(OfficeTask.assigned_to_id == assigned_to_id)
        if overdue_at:
            statement = statement.where(OfficeTask.due_at < overdue_at, OfficeTask.status.not_in(("completed", "closed", "cancelled")))
        if search:
            pattern = f"%{search.strip()}%"
            statement = statement.where(or_(OfficeTask.title.ilike(pattern), OfficeTask.description.ilike(pattern)))
        statement = statement.order_by(OfficeTask.due_at.asc().nulls_last(), OfficeTask.created_at.desc(), OfficeTask.id).limit(limit).offset(offset)
        return list(self.db.scalars(statement).all())

    def validate_references(self, payload):
        constituency = self.db.get(Constituency, payload.constituency_id)
        if constituency is None or not constituency.is_active:
            return False, "constituency"
        if payload.area_id:
            area = self.db.get(ConstituencyArea, payload.area_id)
            if area is None or area.constituency_id != payload.constituency_id or not area.is_active:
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
        if payload.assigned_to_id:
            assignee = self.db.get(User, payload.assigned_to_id)
            if assignee is None or not assignee.is_active:
                return False, "assignee"
        return True, None

    def add(self, task: OfficeTask):
        self.db.add(task)
        self.db.flush()
        return task

    def add_history(self, history: OfficeTaskStatusHistory):
        self.db.add(history)
        self.db.flush()
        return history

    def add_assignment_history(self, history: OfficeTaskAssignmentHistory):
        self.db.add(history)
        self.db.flush()
        return history

    def assignment_history(self, task_id: UUID):
        return list(self.db.scalars(select(OfficeTaskAssignmentHistory).where(
            OfficeTaskAssignmentHistory.task_id == task_id
        ).order_by(OfficeTaskAssignmentHistory.created_at, OfficeTaskAssignmentHistory.id)).all())

    def get_document(self, document_id: UUID):
        return self.db.get(Document, document_id)

    def attachment(self, task_id: UUID, document_id: UUID):
        return self.db.scalar(select(OfficeTaskDocument).where(
            OfficeTaskDocument.task_id == task_id,
            OfficeTaskDocument.document_id == document_id,
        ))

    def attachments(self, task_id: UUID):
        return list(self.db.scalars(select(OfficeTaskDocument).where(
            OfficeTaskDocument.task_id == task_id
        ).order_by(OfficeTaskDocument.created_at, OfficeTaskDocument.id)).all())

    def add_attachment(self, link: OfficeTaskDocument):
        self.db.add(link)
        self.db.flush()
        return link

    def remove_attachment(self, link: OfficeTaskDocument):
        self.db.delete(link)
        self.db.flush()

    def history(self, task_id: UUID):
        return list(self.db.scalars(select(OfficeTaskStatusHistory).where(
            OfficeTaskStatusHistory.task_id == task_id
        ).order_by(OfficeTaskStatusHistory.created_at, OfficeTaskStatusHistory.id)).all())

    def get_grievance(self, grievance_id: UUID):
        return self.db.get(Grievance, grievance_id)

    def grievance_link(self, task_id: UUID, grievance_id: UUID):
        return self.db.scalar(select(OfficeTaskGrievanceLink).where(
            OfficeTaskGrievanceLink.task_id == task_id,
            OfficeTaskGrievanceLink.grievance_id == grievance_id,
        ))

    def grievance_links(self, task_id: UUID):
        return list(self.db.scalars(select(OfficeTaskGrievanceLink).where(
            OfficeTaskGrievanceLink.task_id == task_id
        ).order_by(OfficeTaskGrievanceLink.created_at, OfficeTaskGrievanceLink.id)).all())

    def add_grievance_link(self, link: OfficeTaskGrievanceLink):
        self.db.add(link)
        self.db.flush()
        return link

    def remove_grievance_link(self, link: OfficeTaskGrievanceLink):
        self.db.delete(link)
        self.db.flush()

    def get_active_user(self, user_id: UUID):
        user = self.db.get(User, user_id)
        return user if user is not None and user.is_active else None

    def follow_up(self, task_id: UUID, follow_up_id: UUID, *, for_update: bool = False):
        statement = select(OfficeTaskFollowUp).where(
            OfficeTaskFollowUp.task_id == task_id,
            OfficeTaskFollowUp.id == follow_up_id,
        )
        if for_update:
            statement = statement.with_for_update()
        return self.db.scalar(statement)

    def follow_ups(self, task_id: UUID):
        return list(self.db.scalars(select(OfficeTaskFollowUp).where(
            OfficeTaskFollowUp.task_id == task_id
        ).order_by(OfficeTaskFollowUp.due_at, OfficeTaskFollowUp.created_at, OfficeTaskFollowUp.id)).all())

    def add_follow_up(self, follow_up: OfficeTaskFollowUp):
        self.db.add(follow_up)
        self.db.flush()
        return follow_up
