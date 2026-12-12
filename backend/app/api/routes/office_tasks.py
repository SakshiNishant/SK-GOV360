from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.access_scope import DataClassification, GeographyLevel, GeographyScope, OrganizationLevel, OrganizationScope, ScopeRequirement
from app.core.permissions import require_permission
from app.core.scope_authorization import get_scope_resolver, has_scope_administration_bypass, require_scoped_access, resolve_scope_grants
from app.contracts.data_access import document_scope_requirement
from app.db.session import get_db
from app.models import User
from app.repositories.office_tasks import OfficeTaskRepository
from app.schemas.office_task import OfficeTaskAssignmentHistoryResponse, OfficeTaskCreate, OfficeTaskDocumentResponse, OfficeTaskGrievanceLinkResponse, OfficeTaskHistoryResponse, OfficeTaskResponse, OfficeTaskUpdate
from app.schemas.office_task_follow_up import OfficeTaskFollowUpCreate, OfficeTaskFollowUpResponse, OfficeTaskFollowUpUpdate
from app.services.audit import create_audit_log
from app.services.office_tasks import OfficeTaskService

router = APIRouter(prefix="/api/v1/office-tasks", tags=["Office Tasks"])


def get_service(db: Session = Depends(get_db)):
    return OfficeTaskService(OfficeTaskRepository(db))


def _require_task_scope(task, user: User, resolver):
    if has_scope_administration_bypass(user.id, resolver):
        return
    requirement = ScopeRequirement(
        geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(task.constituency_id)),
        organization=(OrganizationScope(OrganizationLevel.OFFICE, str(task.office_id)) if task.office_id else
                      OrganizationScope(OrganizationLevel.DEPARTMENT, str(task.department_id)) if task.department_id else None),
    )
    require_scoped_access(user_id=user.id, resolver=resolver, requirement=requirement)


def _require_grievance_link_scope(grievance, user: User, resolver):
    requirement = ScopeRequirement(
        geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(grievance.constituency_id)),
        organization=(OrganizationScope(OrganizationLevel.DEPARTMENT, str(grievance.department_id))
                      if grievance.department_id else None),
        record_id=str(grievance.id),
        record_assignment_required=grievance.assigned_to_id is not None,
    )
    require_scoped_access(
        user_id=user.id,
        resolver=resolver,
        requirement=requirement,
        classification=DataClassification.GRIEVANCE_CASE,
        classification_permissions=frozenset({"grievances.view"}),
        resource_type="grievance",
    )


def _audit(db, request, user, task, action, before=None, after=None):
    create_audit_log(
        db=db, user_id=user.id, action=action, module="OFFICE_TASKS", record_id=str(task.id),
        description="Office task operation", ip_address=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None), user_agent=request.headers.get("user-agent"),
        event_category="OFFICE_TASK_MANAGEMENT", target_type="OFFICE_TASK", target_id=str(task.id),
        before_data=before, after_data=after,
    )


@router.get("", response_model=list[OfficeTaskResponse])
def list_tasks(
    task_status: str | None = Query(default=None, alias="status", pattern=r"^(open|in_progress|blocked|completed|closed|cancelled)$"),
    priority: str | None = Query(default=None, pattern=r"^(low|normal|high|urgent)$"),
    constituency_id: UUID | None = None, department_id: UUID | None = None,
    assigned_to_id: UUID | None = None, search: str | None = Query(default=None, max_length=120),
    overdue: bool = False, limit: int = Query(default=50, ge=1, le=100), offset: int = Query(default=0, ge=0),
    service: OfficeTaskService = Depends(get_service),
    current_user: User = Depends(require_permission("office_tasks.view")),
    scope_resolver=Depends(get_scope_resolver),
):
    super_admin = has_scope_administration_bypass(current_user.id, scope_resolver)
    grants = () if super_admin else resolve_scope_grants(current_user.id, scope_resolver)
    return service.list(
        grants=grants, user_id=current_user.id, super_admin=super_admin,
        status=task_status, priority=priority, constituency_id=constituency_id,
        department_id=department_id, assigned_to_id=assigned_to_id, search=search,
        overdue_at=datetime.now(timezone.utc) if overdue else None, limit=limit, offset=offset,
    )


@router.post("", response_model=OfficeTaskResponse, status_code=status.HTTP_201_CREATED)
def create_task(payload: OfficeTaskCreate, request: Request, db: Session = Depends(get_db),
                service: OfficeTaskService = Depends(get_service),
                current_user: User = Depends(require_permission("office_tasks.manage")),
                scope_resolver=Depends(get_scope_resolver)):
    requirement = ScopeRequirement(
        geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(payload.constituency_id)),
        organization=(OrganizationScope(OrganizationLevel.OFFICE, str(payload.office_id)) if payload.office_id else
                      OrganizationScope(OrganizationLevel.DEPARTMENT, str(payload.department_id)) if payload.department_id else None),
    )
    require_scoped_access(user_id=current_user.id, resolver=scope_resolver, requirement=requirement)
    try:
        task = service.create(payload, current_user.id)
        db.flush()
        _audit(db, request, current_user, task, "OFFICE_TASK_CREATED", after={
            "status": task.status, "priority": task.priority,
            "constituency_id": str(task.constituency_id),
            "department_id": str(task.department_id) if task.department_id else None,
            "office_id": str(task.office_id) if task.office_id else None,
            "assigned_to_id": str(task.assigned_to_id) if task.assigned_to_id else None,
        })
        db.commit()
        return task
    except Exception:
        db.rollback()
        raise


@router.get("/{task_id}", response_model=OfficeTaskResponse)
def get_task(task_id: UUID, service: OfficeTaskService = Depends(get_service),
             current_user: User = Depends(require_permission("office_tasks.view")),
             scope_resolver=Depends(get_scope_resolver)):
    task = service.get(task_id)
    _require_task_scope(task, current_user, scope_resolver)
    return task


@router.get("/{task_id}/history", response_model=list[OfficeTaskHistoryResponse])
def get_task_history(task_id: UUID, service: OfficeTaskService = Depends(get_service),
                     current_user: User = Depends(require_permission("office_tasks.view")),
                     scope_resolver=Depends(get_scope_resolver)):
    task = service.get(task_id)
    _require_task_scope(task, current_user, scope_resolver)
    return service.history(task_id)


@router.get("/{task_id}/assignment-history", response_model=list[OfficeTaskAssignmentHistoryResponse])
def get_task_assignment_history(task_id: UUID, service: OfficeTaskService = Depends(get_service),
                                current_user: User = Depends(require_permission("office_tasks.view")),
                                scope_resolver=Depends(get_scope_resolver)):
    task = service.get(task_id)
    _require_task_scope(task, current_user, scope_resolver)
    return service.assignment_history(task_id)


@router.get("/{task_id}/documents", response_model=list[OfficeTaskDocumentResponse])
def list_task_documents(task_id: UUID, service: OfficeTaskService = Depends(get_service),
                        current_user: User = Depends(require_permission("office_tasks.view")),
                        document_viewer: User = Depends(require_permission("documents.view")),
                        scope_resolver=Depends(get_scope_resolver)):
    task = service.get(task_id)
    _require_task_scope(task, current_user, scope_resolver)
    links = service.attachments(task_id)
    for link in links:
        document = service.repository.get_document(link.document_id)
        if document is None:
            continue
        requirement = document_scope_requirement(document)
        if requirement is None:
            raise HTTPException(status_code=403, detail="Document access denied")
        require_scoped_access(user_id=current_user.id, resolver=scope_resolver, requirement=requirement)
    return links


@router.post("/{task_id}/documents/{document_id}", response_model=OfficeTaskDocumentResponse, status_code=status.HTTP_201_CREATED)
def attach_task_document(task_id: UUID, document_id: UUID, request: Request,
                         db: Session = Depends(get_db), service: OfficeTaskService = Depends(get_service),
                         current_user: User = Depends(require_permission("office_tasks.manage")),
                         document_viewer: User = Depends(require_permission("documents.view")),
                         scope_resolver=Depends(get_scope_resolver)):
    task = service.get(task_id)
    _require_task_scope(task, current_user, scope_resolver)
    document = service.repository.get_document(document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    requirement = document_scope_requirement(document)
    if requirement is None:
        raise HTTPException(status_code=403, detail="Document access denied")
    require_scoped_access(user_id=current_user.id, resolver=scope_resolver, requirement=requirement)
    try:
        link = service.attach_document(task, document_id, current_user.id)
        db.flush()
        _audit(db, request, current_user, task, "OFFICE_TASK_DOCUMENT_ATTACHED", after={"document_id": str(document_id)})
        db.commit()
        return link
    except Exception:
        db.rollback()
        raise


@router.delete("/{task_id}/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def detach_task_document(task_id: UUID, document_id: UUID, request: Request,
                         db: Session = Depends(get_db), service: OfficeTaskService = Depends(get_service),
                         current_user: User = Depends(require_permission("office_tasks.manage")),
                         scope_resolver=Depends(get_scope_resolver)):
    task = service.get(task_id)
    _require_task_scope(task, current_user, scope_resolver)
    try:
        service.detach_document(task_id, document_id)
        _audit(db, request, current_user, task, "OFFICE_TASK_DOCUMENT_DETACHED", after={"document_id": str(document_id)})
        db.commit()
    except Exception:
        db.rollback()
        raise


@router.get("/{task_id}/follow-ups", response_model=list[OfficeTaskFollowUpResponse])
def list_task_follow_ups(
    task_id: UUID,
    service: OfficeTaskService = Depends(get_service),
    current_user: User = Depends(require_permission("office_tasks.view")),
    scope_resolver=Depends(get_scope_resolver),
):
    task = service.get(task_id)
    _require_task_scope(task, current_user, scope_resolver)
    try:
        return service.follow_ups(task_id)
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Follow-up storage is unavailable") from exc


@router.post("/{task_id}/follow-ups", response_model=OfficeTaskFollowUpResponse, status_code=status.HTTP_201_CREATED)
def create_task_follow_up(
    task_id: UUID,
    payload: OfficeTaskFollowUpCreate,
    request: Request,
    db: Session = Depends(get_db),
    service: OfficeTaskService = Depends(get_service),
    current_user: User = Depends(require_permission("office_tasks.manage")),
    scope_resolver=Depends(get_scope_resolver),
):
    task = service.get(task_id)
    _require_task_scope(task, current_user, scope_resolver)
    try:
        follow_up = service.create_follow_up(task, payload, current_user.id)
        db.flush()
        _audit(db, request, current_user, task, "OFFICE_TASK_FOLLOW_UP_CREATED", after={
            "follow_up_id": str(follow_up.id),
            "due_at": follow_up.due_at.isoformat(),
            "assigned_to_id": str(follow_up.assigned_to_id) if follow_up.assigned_to_id else None,
        })
        db.commit()
        return follow_up
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Follow-up storage is unavailable") from exc
    except Exception:
        db.rollback()
        raise


@router.patch("/{task_id}/follow-ups/{follow_up_id}", response_model=OfficeTaskFollowUpResponse)
def update_task_follow_up(
    task_id: UUID,
    follow_up_id: UUID,
    payload: OfficeTaskFollowUpUpdate,
    request: Request,
    db: Session = Depends(get_db),
    service: OfficeTaskService = Depends(get_service),
    current_user: User = Depends(require_permission("office_tasks.manage")),
    scope_resolver=Depends(get_scope_resolver),
):
    task = service.get(task_id)
    _require_task_scope(task, current_user, scope_resolver)
    try:
        follow_up = service.update_follow_up(task_id, follow_up_id, payload)
        db.flush()
        _audit(db, request, current_user, task, "OFFICE_TASK_FOLLOW_UP_UPDATED", after={
            "follow_up_id": str(follow_up.id), "status": follow_up.status,
        })
        db.commit()
        return follow_up
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Follow-up storage is unavailable") from exc
    except Exception:
        db.rollback()
        raise


@router.get("/{task_id}/grievances", response_model=list[OfficeTaskGrievanceLinkResponse])
def list_task_grievances(
    task_id: UUID,
    service: OfficeTaskService = Depends(get_service),
    current_user: User = Depends(require_permission("office_tasks.view")),
    grievance_viewer: User = Depends(require_permission("grievances.view")),
    scope_resolver=Depends(get_scope_resolver),
):
    task = service.get(task_id)
    _require_task_scope(task, current_user, scope_resolver)
    visible_links = []
    for link in service.grievance_links(task_id):
        grievance = service.repository.get_grievance(link.grievance_id)
        if grievance is None:
            continue
        try:
            _require_grievance_link_scope(grievance, current_user, scope_resolver)
        except HTTPException as exc:
            if exc.status_code == 403:
                continue
            raise
        visible_links.append(link)
    return visible_links


@router.post("/{task_id}/grievances/{grievance_id}", response_model=OfficeTaskGrievanceLinkResponse, status_code=status.HTTP_201_CREATED)
def link_task_grievance(
    task_id: UUID,
    grievance_id: UUID,
    request: Request,
    db: Session = Depends(get_db),
    service: OfficeTaskService = Depends(get_service),
    current_user: User = Depends(require_permission("office_tasks.manage")),
    grievance_viewer: User = Depends(require_permission("grievances.view")),
    scope_resolver=Depends(get_scope_resolver),
):
    task = service.get(task_id)
    _require_task_scope(task, current_user, scope_resolver)
    grievance = service.repository.get_grievance(grievance_id)
    if grievance is None:
        raise HTTPException(status_code=404, detail="Grievance not found")
    _require_grievance_link_scope(grievance, current_user, scope_resolver)
    try:
        link = service.link_grievance(task, grievance_id, current_user.id)
        db.flush()
        _audit(db, request, current_user, task, "OFFICE_TASK_GRIEVANCE_LINKED", after={
            "grievance_id": str(grievance_id),
        })
        db.commit()
        return link
    except Exception:
        db.rollback()
        raise


@router.delete("/{task_id}/grievances/{grievance_id}", status_code=status.HTTP_204_NO_CONTENT)
def unlink_task_grievance(
    task_id: UUID,
    grievance_id: UUID,
    request: Request,
    db: Session = Depends(get_db),
    service: OfficeTaskService = Depends(get_service),
    current_user: User = Depends(require_permission("office_tasks.manage")),
    grievance_viewer: User = Depends(require_permission("grievances.view")),
    scope_resolver=Depends(get_scope_resolver),
):
    task = service.get(task_id)
    _require_task_scope(task, current_user, scope_resolver)
    grievance = service.repository.get_grievance(grievance_id)
    if grievance is None:
        raise HTTPException(status_code=404, detail="Grievance not found")
    _require_grievance_link_scope(grievance, current_user, scope_resolver)
    try:
        service.unlink_grievance(task_id, grievance_id)
        _audit(db, request, current_user, task, "OFFICE_TASK_GRIEVANCE_UNLINKED", after={
            "grievance_id": str(grievance_id),
        })
        db.commit()
    except Exception:
        db.rollback()
        raise


@router.patch("/{task_id}", response_model=OfficeTaskResponse)
def update_task(task_id: UUID, payload: OfficeTaskUpdate, request: Request,
                db: Session = Depends(get_db), service: OfficeTaskService = Depends(get_service),
                current_user: User = Depends(require_permission("office_tasks.manage")),
                scope_resolver=Depends(get_scope_resolver)):
    task = service.get(task_id)
    _require_task_scope(task, current_user, scope_resolver)
    try:
        before = {"status": task.status, "priority": task.priority,
                  "assigned_to_id": str(task.assigned_to_id) if task.assigned_to_id else None,
                  "due_at": task.due_at.isoformat() if task.due_at else None}
        task, changes, previous_status = service.update(task_id, payload, current_user.id)
        db.flush()
        _audit(db, request, current_user, task, "OFFICE_TASK_UPDATED", before=before, after={
            key: (str(value) if isinstance(value, UUID) else value.isoformat() if isinstance(value, datetime) else value)
            for key, value in changes.items()
            if key in {"status", "priority", "assigned_to_id", "due_at"}
        })
        db.commit()
        return task
    except Exception:
        db.rollback()
        raise
