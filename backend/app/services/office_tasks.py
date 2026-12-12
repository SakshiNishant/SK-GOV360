from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException

from app.contracts.data_access import document_scope_requirement
from app.core.access_scope import GeographyLevel, GeographyScope, OrganizationLevel, OrganizationScope, ScopeRequirement
from app.models import OfficeTask, OfficeTaskAssignmentHistory, OfficeTaskDocument, OfficeTaskFollowUp, OfficeTaskGrievanceLink, OfficeTaskStatusHistory


ALLOWED_TASK_TRANSITIONS = {
    "open": {"in_progress", "cancelled"},
    "in_progress": {"blocked", "completed", "cancelled"},
    "blocked": {"in_progress", "completed", "cancelled"},
    "completed": {"closed"},
    "closed": set(),
    "cancelled": set(),
}


class OfficeTaskService:
    def __init__(self, repository):
        self.repository = repository

    def list(self, **filters):
        return self.repository.list(**filters)

    def get(self, task_id: UUID):
        task = self.repository.get(task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Office task not found")
        return task

    def history(self, task_id: UUID):
        self.get(task_id)
        return self.repository.history(task_id)

    def assignment_history(self, task_id: UUID):
        self.get(task_id)
        return self.repository.assignment_history(task_id)

    def grievance_links(self, task_id: UUID):
        self.get(task_id)
        return self.repository.grievance_links(task_id)

    def link_grievance(self, task, grievance_id: UUID, actor_id: UUID):
        grievance = self.repository.get_grievance(grievance_id)
        if grievance is None:
            raise HTTPException(status_code=404, detail="Grievance not found")
        # Keep the association within the same operational geography and department.
        # No contact, narrative, or resolution data is copied into the task module.
        if (grievance.constituency_id, grievance.area_id, grievance.department_id) != (
            task.constituency_id, task.area_id, task.department_id
        ):
            raise HTTPException(status_code=404, detail="Grievance not found")
        existing = self.repository.grievance_link(task.id, grievance_id)
        if existing is not None:
            return existing
        return self.repository.add_grievance_link(OfficeTaskGrievanceLink(
            task_id=task.id, grievance_id=grievance_id, added_by_id=actor_id,
        ))

    def unlink_grievance(self, task_id: UUID, grievance_id: UUID):
        link = self.repository.grievance_link(task_id, grievance_id)
        if link is None:
            raise HTTPException(status_code=404, detail="Task grievance link not found")
        self.repository.remove_grievance_link(link)

    def follow_ups(self, task_id: UUID):
        self.get(task_id)
        return self.repository.follow_ups(task_id)

    def create_follow_up(self, task, payload, actor_id: UUID):
        if task.status in {"closed", "cancelled"}:
            raise HTTPException(status_code=409, detail="Closed or cancelled tasks cannot receive new follow-ups")
        if payload.due_at.tzinfo is None or payload.due_at.utcoffset() is None:
            raise HTTPException(status_code=422, detail="Follow-up due date must include a timezone")
        if payload.assigned_to_id is not None and self.repository.get_active_user(payload.assigned_to_id) is None:
            raise HTTPException(status_code=400, detail="Invalid or inactive follow-up assignee")
        return self.repository.add_follow_up(OfficeTaskFollowUp(
            task_id=task.id,
            due_at=payload.due_at,
            assigned_to_id=payload.assigned_to_id,
            created_by_id=actor_id,
            status="open",
        ))

    def update_follow_up(self, task_id: UUID, follow_up_id: UUID, payload):
        follow_up = self.repository.follow_up(task_id, follow_up_id, for_update=True)
        if follow_up is None:
            raise HTTPException(status_code=404, detail="Task follow-up not found")
        if follow_up.status != "open":
            raise HTTPException(status_code=409, detail="Only open follow-ups can be updated")
        follow_up.status = payload.status
        follow_up.completed_at = datetime.now(timezone.utc) if payload.status == "completed" else None
        self.repository.db.flush()
        return follow_up

    def attachments(self, task_id: UUID):
        self.get(task_id)
        return self.repository.attachments(task_id)

    def attach_document(self, task, document_id: UUID, actor_id: UUID):
        document = self.repository.get_document(document_id)
        if document is None or document.status != "active":
            raise HTTPException(status_code=404, detail="Document not found")
        document_scope = document_scope_requirement(document)
        task_scope = ScopeRequirement(
            geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(task.constituency_id)),
            organization=(OrganizationScope(OrganizationLevel.OFFICE, str(task.office_id)) if task.office_id else
                          OrganizationScope(OrganizationLevel.DEPARTMENT, str(task.department_id)) if task.department_id else None),
        )
        if document_scope is None or (document_scope.geography, document_scope.organization) != (task_scope.geography, task_scope.organization):
            raise HTTPException(status_code=403, detail="Document access denied")
        existing = self.repository.attachment(task.id, document_id)
        if existing is not None:
            return existing
        return self.repository.add_attachment(OfficeTaskDocument(
            task_id=task.id, document_id=document_id, added_by_id=actor_id,
        ))

    def detach_document(self, task_id: UUID, document_id: UUID):
        link = self.repository.attachment(task_id, document_id)
        if link is None:
            raise HTTPException(status_code=404, detail="Task document link not found")
        self.repository.remove_attachment(link)

    def create(self, payload, actor_id: UUID):
        valid, reference = self.repository.validate_references(payload)
        if not valid:
            raise HTTPException(status_code=400, detail=f"Invalid or inactive {reference}")
        if payload.due_at is not None and payload.due_at.tzinfo is None:
            raise HTTPException(status_code=422, detail="Due date must include a timezone")
        task = OfficeTask(**payload.model_dump(), created_by_id=actor_id, status="open")
        self.repository.add(task)
        self.repository.add_history(OfficeTaskStatusHistory(
            task_id=task.id, actor_id=actor_id, from_status=None, to_status="open"
        ))
        if task.assigned_to_id is not None:
            self.repository.add_assignment_history(OfficeTaskAssignmentHistory(
                task_id=task.id, actor_id=actor_id,
                from_user_id=None, to_user_id=task.assigned_to_id,
            ))
        return task

    def update(self, task_id: UUID, payload, actor_id: UUID):
        task = self.repository.get(task_id, for_update=True)
        if task is None:
            raise HTTPException(status_code=404, detail="Office task not found")
        changes = payload.model_dump(exclude_unset=True)
        if "due_at" in changes and changes["due_at"] is not None and changes["due_at"].tzinfo is None:
            raise HTTPException(status_code=422, detail="Due date must include a timezone")
        new_status = changes.get("status")
        if new_status is not None and new_status != task.status and new_status not in ALLOWED_TASK_TRANSITIONS[task.status]:
            raise HTTPException(status_code=409, detail="Invalid office task status transition")
        if "assigned_to_id" in changes and changes["assigned_to_id"] is not None:
            from types import SimpleNamespace
            valid, reference = self.repository.validate_references(SimpleNamespace(
                constituency_id=task.constituency_id, area_id=task.area_id,
                department_id=task.department_id, office_id=task.office_id,
                assigned_to_id=changes["assigned_to_id"],
            ))
            if not valid:
                raise HTTPException(status_code=400, detail=f"Invalid or inactive {reference}")
        previous_status = task.status
        previous_assignee = task.assigned_to_id
        for key, value in changes.items():
            setattr(task, key, value)
        if new_status is not None and new_status != previous_status:
            if new_status == "completed":
                task.completed_at = datetime.now(timezone.utc)
            elif previous_status == "completed" and new_status != "closed":
                task.completed_at = None
            self.repository.add_history(OfficeTaskStatusHistory(
                task_id=task.id, actor_id=actor_id,
                from_status=previous_status, to_status=new_status,
            ))
        if "assigned_to_id" in changes and changes["assigned_to_id"] != previous_assignee:
            self.repository.add_assignment_history(OfficeTaskAssignmentHistory(
                task_id=task.id, actor_id=actor_id,
                from_user_id=previous_assignee, to_user_id=changes["assigned_to_id"],
            ))
        self.repository.db.flush()
        return task, changes, previous_status
