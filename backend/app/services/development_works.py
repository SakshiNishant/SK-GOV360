from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import UUID

from fastapi import HTTPException

from app.contracts.data_access import document_scope_requirement
from app.core.access_scope import GeographyLevel, GeographyScope, OrganizationLevel, OrganizationScope, ScopeRequirement
from app.models import (
    DevelopmentWork, DevelopmentWorkDocument, DevelopmentWorkMilestone,
    DevelopmentWorkProgressHistory, DevelopmentWorkStatusHistory, DevelopmentWorkTask,
)

WORK_TRANSITIONS = {
    "planned": {"in_progress", "cancelled"},
    "in_progress": {"on_hold", "completed", "cancelled"},
    "on_hold": {"in_progress", "completed", "cancelled"},
    "completed": {"closed"},
    "closed": set(),
    "cancelled": set(),
}
MILESTONE_TRANSITIONS = {
    "pending": {"in_progress", "skipped"},
    "in_progress": {"completed", "skipped"},
    "completed": set(),
    "skipped": set(),
}


class DevelopmentWorkService:
    def __init__(self, repository):
        self.repository = repository

    def list(self, **filters):
        return self.repository.list(**filters)

    def get(self, work_id: UUID, for_update: bool = False):
        work = self.repository.get(work_id, for_update=for_update)
        if work is None:
            raise HTTPException(status_code=404, detail="Development work not found")
        return work

    def create(self, payload, actor_id: UUID):
        valid, reason = self.repository.validate_references(payload)
        if not valid:
            raise HTTPException(status_code=400, detail=f"Invalid or inactive {reason}")
        work = DevelopmentWork(**payload.model_dump(), created_by_id=actor_id,
                               status="planned", progress_percent=0)
        self.repository.add(work)
        self.repository.add_status_history(DevelopmentWorkStatusHistory(
            work_id=work.id, actor_id=actor_id, from_status=None, to_status="planned",
        ))
        return work

    def update(self, work_id: UUID, payload, actor_id: UUID):
        work = self.get(work_id, for_update=True)
        changes = payload.model_dump(exclude_unset=True)
        effective = {key: getattr(work, key) for key in (
            "constituency_id", "area_id", "department_id", "office_id", "start_date",
            "expected_completion_date", "actual_completion_date", "estimated_cost", "approved_budget",
        )}
        effective.update(changes)
        valid, reason = self.repository.validate_references(SimpleNamespace(**effective))
        if not valid:
            raise HTTPException(status_code=400, detail=f"Invalid or inactive {reason}")

        old_status = work.status
        old_progress = work.progress_percent
        new_status = changes.get("status", old_status)
        new_progress = changes.get("progress_percent", old_progress)
        actual_completion = changes.get("actual_completion_date", work.actual_completion_date)
        if new_status != old_status and new_status not in WORK_TRANSITIONS[old_status]:
            raise HTTPException(status_code=409, detail="Invalid development work status transition")
        if new_status in {"completed", "closed"} and (new_progress != 100 or actual_completion is None):
            raise HTTPException(status_code=422, detail="Completion requires 100 percent progress and an actual completion date")
        if new_status not in {"completed", "closed"} and "actual_completion_date" in changes and actual_completion is not None:
            raise HTTPException(status_code=422, detail="Actual completion date is only valid for completed work")

        for key, value in changes.items():
            setattr(work, key, value)
        if new_status != old_status:
            self.repository.add_status_history(DevelopmentWorkStatusHistory(
                work_id=work.id, actor_id=actor_id, from_status=old_status, to_status=new_status,
            ))
        if new_progress != old_progress:
            self.repository.add_progress_history(DevelopmentWorkProgressHistory(
                work_id=work.id, actor_id=actor_id, from_progress=old_progress, to_progress=new_progress,
            ))
        self.repository.db.flush()
        return work, changes, old_status, old_progress

    def status_history(self, work_id):
        self.get(work_id)
        return self.repository.status_history(work_id)

    def progress_history(self, work_id):
        self.get(work_id)
        return self.repository.progress_history(work_id)

    def milestones(self, work_id):
        self.get(work_id)
        return self.repository.list_milestones(work_id)

    def create_milestone(self, work_id, payload, actor_id):
        work = self.get(work_id, for_update=True)
        if work.status in {"completed", "closed", "cancelled"}:
            raise HTTPException(status_code=409, detail="Milestones cannot be added to a terminal work record")
        return self.repository.add_milestone(DevelopmentWorkMilestone(
            work_id=work.id, created_by_id=actor_id, status="pending", **payload.model_dump(),
        ))

    def update_milestone(self, work_id, milestone_id, payload):
        milestone = self.repository.get_milestone(milestone_id, for_update=True)
        if milestone is None or milestone.work_id != work_id:
            raise HTTPException(status_code=404, detail="Milestone not found")
        changes = payload.model_dump(exclude_unset=True)
        new_status = changes.get("status", milestone.status)
        old_status = milestone.status
        if new_status != milestone.status and new_status not in MILESTONE_TRANSITIONS[milestone.status]:
            raise HTTPException(status_code=409, detail="Invalid milestone status transition")
        for key, value in changes.items():
            setattr(milestone, key, value)
        if new_status == "completed" and old_status != "completed":
            milestone.completed_at = datetime.now(timezone.utc)
        elif new_status != "completed":
            milestone.completed_at = None
        self.repository.db.flush()
        return milestone, changes

    def attach_document(self, work, document_id: UUID, actor_id: UUID):
        document = self.repository.get_document(document_id)
        if document is None or document.status != "active":
            raise HTTPException(status_code=404, detail="Document not found")
        requirement = document_scope_requirement(document)
        if requirement is None:
            raise HTTPException(status_code=403, detail="Document access denied")
        if not work_has_scope(work, requirement):
            raise HTTPException(status_code=403, detail="Document access denied")
        existing = self.repository.find_document_link(work.id, document_id)
        if existing:
            return existing
        return self.repository.add_document_link(DevelopmentWorkDocument(
            work_id=work.id, document_id=document_id, added_by_id=actor_id,
        ))

    def documents(self, work_id):
        self.get(work_id)
        return self.repository.document_links(work_id)

    def detach_document(self, work_id, document_id):
        link = self.repository.find_document_link(work_id, document_id)
        if link is None:
            raise HTTPException(status_code=404, detail="Work document link not found")
        self.repository.delete_document_link(link)

    def tasks(self, work_id):
        self.get(work_id)
        return self.repository.task_links(work_id)

    def attach_task(self, work, task_id: UUID, actor_id: UUID):
        task = self.repository.get_task(task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Office task not found")
        if (task.constituency_id, task.department_id, task.office_id) != (
            work.constituency_id, work.department_id, work.office_id
        ):
            raise HTTPException(status_code=403, detail="Office task access denied")
        existing = self.repository.find_task_link(work.id, task_id)
        if existing:
            return existing
        return self.repository.add_task_link(DevelopmentWorkTask(
            work_id=work.id, task_id=task_id, linked_by_id=actor_id,
        ))

    def detach_task(self, work_id, task_id):
        link = self.repository.find_task_link(work_id, task_id)
        if link is None:
            raise HTTPException(status_code=404, detail="Work task link not found")
        self.repository.delete_task_link(link)


def work_requirement(work, geography: GeographyScope) -> ScopeRequirement:
    organization = (
        OrganizationScope(OrganizationLevel.OFFICE, str(work.office_id)) if work.office_id else
        OrganizationScope(OrganizationLevel.DEPARTMENT, str(work.department_id)) if work.department_id else None
    )
    return ScopeRequirement(geography=geography, organization=organization)


def work_has_scope(work, requirement: ScopeRequirement) -> bool:
    """Document metadata must match one exact canonical geography level and org tuple."""
    if requirement.organization != work_requirement(work, requirement.geography).organization:
        return False
    geography = requirement.geography
    if geography is None:
        return False
    if geography.level is GeographyLevel.CONSTITUENCY:
        return geography.identifier == str(work.constituency_id).casefold()
    if geography.level is GeographyLevel.DISTRICT:
        return geography.identifier == str(getattr(work, "district", "")).strip().casefold()
    if geography.level is GeographyLevel.STATE:
        return geography.identifier == str(getattr(work, "state", "")).strip().casefold()
    return False
