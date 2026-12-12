from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.contracts.data_access import document_scope_requirement
from app.core.access_scope import GeographyLevel, GeographyScope, ScopeRequirement, scope_matches
from app.core.permissions import require_permission
from app.core.scope_authorization import (
    get_scope_resolver, has_scope_administration_bypass,
    require_scoped_access, resolve_scope_grants,
)
from app.db.session import get_db
from app.models import User
from app.repositories.development_works import DevelopmentWorkRepository
from app.schemas.development_work import (
    DevelopmentWorkCreate, DevelopmentWorkResponse, DevelopmentWorkUpdate,
    WorkDocumentResponse, WorkMilestoneCreate, WorkMilestoneResponse,
    WorkMilestoneUpdate, WorkProgressHistoryResponse, WorkStatusHistoryResponse,
    WorkTaskLinkResponse,
)
from app.services.audit import create_audit_log
from app.services.development_works import DevelopmentWorkService, work_requirement

router = APIRouter(prefix="/api/v1/development-works", tags=["Development Works"])


def get_service(db: Session = Depends(get_db)):
    return DevelopmentWorkService(DevelopmentWorkRepository(db))


def _geographic_options(work, constituency):
    options = [
        GeographyScope(GeographyLevel.CONSTITUENCY, str(work.constituency_id)),
    ]
    if constituency.district:
        options.append(GeographyScope(GeographyLevel.DISTRICT, constituency.district))
    if constituency.state:
        options.append(GeographyScope(GeographyLevel.STATE, constituency.state))
    return options


def _require_work_scope(user, resolver, work, constituency=None):
    if has_scope_administration_bypass(user.id, resolver):
        return
    if constituency is None:
        constituency = work
    grants = resolve_scope_grants(user.id, resolver)
    organization_requirement = work_requirement(
        work,
        GeographyScope(GeographyLevel.CONSTITUENCY, str(work.constituency_id)),
    ).organization
    for geography in _geographic_options(work, constituency):
        requirement = ScopeRequirement(
            geography=geography,
            organization=organization_requirement,
            record_id=str(work.id) if getattr(work, "id", None) else None,
        )
        if any(scope_matches(requirement, (grant,)) for grant in grants):
            return
    raise HTTPException(status_code=403, detail="Access denied")


def _require_document_scope(user, resolver, document):
    requirement = document_scope_requirement(document)
    if requirement is None:
        raise HTTPException(status_code=403, detail="Document access denied")
    require_scoped_access(user_id=user.id, resolver=resolver, requirement=requirement)


def _require_linked_task_scope(user, resolver, task):
    if has_scope_administration_bypass(user.id, resolver):
        return
    grants = resolve_scope_grants(user.id, resolver)
    from app.core.access_scope import OrganizationLevel, OrganizationScope
    organization = (
        OrganizationScope(OrganizationLevel.OFFICE, str(task.office_id)) if task.office_id else
        OrganizationScope(OrganizationLevel.DEPARTMENT, str(task.department_id)) if task.department_id else None
    )
    requirement = ScopeRequirement(
        geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(task.constituency_id)),
        organization=organization,
        record_id=str(task.id),
    )
    if not any(scope_matches(requirement, (grant,)) for grant in grants):
        raise HTTPException(status_code=403, detail="Access denied")


def _audit(db, request, user, work, action, *, before=None, after=None):
    create_audit_log(
        db=db, user_id=user.id, action=action, module="DEVELOPMENT_WORKS",
        record_id=str(work.id), description="Development work operation",
        ip_address=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
        user_agent=request.headers.get("user-agent"),
        event_category="DEVELOPMENT_WORK_MANAGEMENT",
        target_type="DEVELOPMENT_WORK", target_id=str(work.id),
        before_data=before, after_data=after,
    )


@router.get("", response_model=list[DevelopmentWorkResponse])
def list_works(
    work_status: str | None = Query(default=None, alias="status", pattern=r"^(planned|in_progress|on_hold|completed|closed|cancelled)$"),
    category: str | None = Query(default=None, max_length=80),
    constituency_id: UUID | None = None,
    department_id: UUID | None = None,
    district: str | None = Query(default=None, max_length=150),
    state: str | None = Query(default=None, max_length=150),
    financial_year: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    search: str | None = Query(default=None, max_length=150),
    delayed: bool = False,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    service: DevelopmentWorkService = Depends(get_service),
    current_user: User = Depends(require_permission("development.view")),
    scope_resolver=Depends(get_scope_resolver),
):
    is_admin = has_scope_administration_bypass(current_user.id, scope_resolver)
    grants = () if is_admin else resolve_scope_grants(current_user.id, scope_resolver)
    return service.list(
        grants=grants, super_admin=is_admin, status=work_status,
        category=category, constituency_id=constituency_id, department_id=department_id,
        district=district, state=state, financial_year=financial_year, search=search,
        delayed_at=date.today() if delayed else None, limit=limit, offset=offset,
    )


@router.post("", response_model=DevelopmentWorkResponse, status_code=status.HTTP_201_CREATED)
def create_work(payload: DevelopmentWorkCreate, request: Request,
                db: Session = Depends(get_db), service: DevelopmentWorkService = Depends(get_service),
                current_user: User = Depends(require_permission("development.manage")),
                scope_resolver=Depends(get_scope_resolver)):
    constituency = service.repository.get_constituency(payload.constituency_id)
    if constituency is None or not constituency.is_active:
        raise HTTPException(status_code=400, detail="Invalid or inactive constituency")
    candidate = type("WorkScope", (), {
        "id": None, "constituency_id": payload.constituency_id,
        "department_id": payload.department_id, "office_id": payload.office_id,
    })()
    candidate.district = constituency.district
    candidate.state = constituency.state
    _require_work_scope(current_user, scope_resolver, candidate, constituency)
    try:
        work = service.create(payload, current_user.id)
        db.flush()
        _audit(db, request, current_user, work, "DEVELOPMENT_WORK_CREATED", after={
            "status": work.status, "progress_percent": work.progress_percent,
            "constituency_id": str(work.constituency_id),
            "department_id": str(work.department_id) if work.department_id else None,
            "office_id": str(work.office_id) if work.office_id else None,
        })
        db.commit()
        return work
    except Exception:
        db.rollback()
        raise


@router.get("/{work_id}", response_model=DevelopmentWorkResponse)
def get_work(work_id: UUID, service: DevelopmentWorkService = Depends(get_service),
             current_user: User = Depends(require_permission("development.view")),
             scope_resolver=Depends(get_scope_resolver)):
    work = service.get(work_id)
    _require_work_scope(current_user, scope_resolver, work)
    return work


@router.patch("/{work_id}", response_model=DevelopmentWorkResponse)
def update_work(work_id: UUID, payload: DevelopmentWorkUpdate, request: Request,
                db: Session = Depends(get_db), service: DevelopmentWorkService = Depends(get_service),
                current_user: User = Depends(require_permission("development.manage")),
                scope_resolver=Depends(get_scope_resolver)):
    work = service.get(work_id, for_update=True)
    constituency = service.repository.get_constituency(work.constituency_id)
    _require_work_scope(current_user, scope_resolver, work, constituency)
    changes = payload.model_dump(exclude_unset=True)
    target = type("WorkScope", (), {
        "id": work.id, "constituency_id": work.constituency_id,
        "department_id": changes.get("department_id", work.department_id),
        "office_id": changes.get("office_id", work.office_id),
    })()
    target.district, target.state = work.district, work.state
    _require_work_scope(current_user, scope_resolver, target, constituency)
    try:
        old = {"status": work.status, "progress_percent": work.progress_percent}
        updated, changes, old_status, old_progress = service.update(work_id, payload, current_user.id)
        db.flush()
        _audit(db, request, current_user, updated, "DEVELOPMENT_WORK_UPDATED", before=old, after={
            "status": updated.status, "progress_percent": updated.progress_percent,
            "changed_fields": sorted(changes.keys()),
        })
        db.commit()
        return updated
    except Exception:
        db.rollback()
        raise


@router.get("/{work_id}/status-history", response_model=list[WorkStatusHistoryResponse])
def status_history(work_id: UUID, service: DevelopmentWorkService = Depends(get_service),
                   current_user: User = Depends(require_permission("development.view")),
                   scope_resolver=Depends(get_scope_resolver)):
    work = service.get(work_id)
    _require_work_scope(current_user, scope_resolver, work)
    return service.status_history(work_id)


@router.get("/{work_id}/progress-history", response_model=list[WorkProgressHistoryResponse])
def progress_history(work_id: UUID, service: DevelopmentWorkService = Depends(get_service),
                     current_user: User = Depends(require_permission("development.view")),
                     scope_resolver=Depends(get_scope_resolver)):
    work = service.get(work_id)
    _require_work_scope(current_user, scope_resolver, work)
    return service.progress_history(work_id)


@router.get("/{work_id}/milestones", response_model=list[WorkMilestoneResponse])
def list_milestones(work_id: UUID, service: DevelopmentWorkService = Depends(get_service),
                    current_user: User = Depends(require_permission("development.view")),
                    scope_resolver=Depends(get_scope_resolver)):
    work = service.get(work_id)
    _require_work_scope(current_user, scope_resolver, work)
    return service.milestones(work_id)


@router.post("/{work_id}/milestones", response_model=WorkMilestoneResponse, status_code=status.HTTP_201_CREATED)
def create_milestone(work_id: UUID, payload: WorkMilestoneCreate, request: Request,
                     db: Session = Depends(get_db), service: DevelopmentWorkService = Depends(get_service),
                     current_user: User = Depends(require_permission("development.manage")),
                     scope_resolver=Depends(get_scope_resolver)):
    work = service.get(work_id, for_update=True)
    _require_work_scope(current_user, scope_resolver, work)
    try:
        milestone = service.create_milestone(work_id, payload, current_user.id)
        db.flush()
        _audit(db, request, current_user, work, "DEVELOPMENT_WORK_MILESTONE_CREATED", after={"milestone_id": str(milestone.id)})
        db.commit()
        return milestone
    except Exception:
        db.rollback()
        raise


@router.patch("/{work_id}/milestones/{milestone_id}", response_model=WorkMilestoneResponse)
def update_milestone(work_id: UUID, milestone_id: UUID, payload: WorkMilestoneUpdate, request: Request,
                     db: Session = Depends(get_db), service: DevelopmentWorkService = Depends(get_service),
                     current_user: User = Depends(require_permission("development.manage")),
                     scope_resolver=Depends(get_scope_resolver)):
    work = service.get(work_id, for_update=True)
    _require_work_scope(current_user, scope_resolver, work)
    try:
        milestone, changes = service.update_milestone(work_id, milestone_id, payload)
        db.flush()
        _audit(db, request, current_user, work, "DEVELOPMENT_WORK_MILESTONE_UPDATED",
               after={"milestone_id": str(milestone.id), "changed_fields": sorted(changes.keys())})
        db.commit()
        return milestone
    except Exception:
        db.rollback()
        raise


@router.get("/{work_id}/documents", response_model=list[WorkDocumentResponse])
def list_documents(work_id: UUID, service: DevelopmentWorkService = Depends(get_service),
                   current_user: User = Depends(require_permission("development.view")),
                   document_user: User = Depends(require_permission("documents.view")),
                   scope_resolver=Depends(get_scope_resolver)):
    work = service.get(work_id)
    _require_work_scope(current_user, scope_resolver, work)
    links = service.documents(work_id)
    for link in links:
        document = service.repository.get_document(link.document_id)
        if document is None:
            raise HTTPException(status_code=404, detail="Linked document not found")
        _require_document_scope(current_user, scope_resolver, document)
    return links


@router.post("/{work_id}/documents/{document_id}", response_model=WorkDocumentResponse, status_code=status.HTTP_201_CREATED)
def attach_document(work_id: UUID, document_id: UUID, request: Request,
                    db: Session = Depends(get_db), service: DevelopmentWorkService = Depends(get_service),
                    current_user: User = Depends(require_permission("development.manage")),
                    document_user: User = Depends(require_permission("documents.view")),
                    scope_resolver=Depends(get_scope_resolver)):
    work = service.get(work_id, for_update=True)
    _require_work_scope(current_user, scope_resolver, work)
    document = service.repository.get_document(document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    _require_document_scope(current_user, scope_resolver, document)
    try:
        link = service.attach_document(work, document_id, current_user.id)
        db.flush()
        _audit(db, request, current_user, work, "DEVELOPMENT_WORK_DOCUMENT_ATTACHED", after={"document_id": str(document_id)})
        db.commit()
        return link
    except Exception:
        db.rollback()
        raise


@router.delete("/{work_id}/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def detach_document(work_id: UUID, document_id: UUID, request: Request, db: Session = Depends(get_db),
                    service: DevelopmentWorkService = Depends(get_service),
                    current_user: User = Depends(require_permission("development.manage")),
                    scope_resolver=Depends(get_scope_resolver)):
    work = service.get(work_id, for_update=True)
    _require_work_scope(current_user, scope_resolver, work)
    try:
        service.detach_document(work_id, document_id)
        _audit(db, request, current_user, work, "DEVELOPMENT_WORK_DOCUMENT_DETACHED", after={"document_id": str(document_id)})
        db.commit()
    except Exception:
        db.rollback()
        raise


@router.get("/{work_id}/tasks", response_model=list[WorkTaskLinkResponse])
def list_linked_tasks(work_id: UUID, service: DevelopmentWorkService = Depends(get_service),
                      current_user: User = Depends(require_permission("development.view")),
                      task_user: User = Depends(require_permission("office_tasks.view")),
                      scope_resolver=Depends(get_scope_resolver)):
    work = service.get(work_id)
    _require_work_scope(current_user, scope_resolver, work)
    links = service.tasks(work_id)
    for link in links:
        task = service.repository.get_task(link.task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Linked office task not found")
        _require_linked_task_scope(current_user, scope_resolver, task)
    return links


@router.post("/{work_id}/tasks/{task_id}", response_model=WorkTaskLinkResponse, status_code=status.HTTP_201_CREATED)
def link_task(work_id: UUID, task_id: UUID, request: Request, db: Session = Depends(get_db),
              service: DevelopmentWorkService = Depends(get_service),
              current_user: User = Depends(require_permission("development.manage")),
              task_user: User = Depends(require_permission("office_tasks.view")),
              scope_resolver=Depends(get_scope_resolver)):
    work = service.get(work_id, for_update=True)
    _require_work_scope(current_user, scope_resolver, work)
    task = service.repository.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Office task not found")
    _require_linked_task_scope(current_user, scope_resolver, task)
    try:
        link = service.attach_task(work, task_id, current_user.id)
        db.flush()
        _audit(db, request, current_user, work, "DEVELOPMENT_WORK_TASK_LINKED", after={"task_id": str(task_id)})
        db.commit()
        return link
    except Exception:
        db.rollback()
        raise


@router.delete("/{work_id}/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def unlink_task(work_id: UUID, task_id: UUID, request: Request, db: Session = Depends(get_db),
                service: DevelopmentWorkService = Depends(get_service),
                current_user: User = Depends(require_permission("development.manage")),
                scope_resolver=Depends(get_scope_resolver)):
    work = service.get(work_id, for_update=True)
    _require_work_scope(current_user, scope_resolver, work)
    try:
        service.detach_task(work_id, task_id)
        _audit(db, request, current_user, work, "DEVELOPMENT_WORK_TASK_UNLINKED", after={"task_id": str(task_id)})
        db.commit()
    except Exception:
        db.rollback()
        raise
