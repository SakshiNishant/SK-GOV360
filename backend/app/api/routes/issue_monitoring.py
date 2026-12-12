from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.core.access_scope import GeographyLevel, GeographyScope, OrganizationLevel, OrganizationScope, ScopeRequirement
from app.core.permissions import require_permission
from app.core.scope_authorization import get_scope_resolver, has_scope_administration_bypass, require_scoped_access, resolve_scope_grants
from app.db.session import get_db
from app.models import User
from app.repositories.issue_monitoring import IssueMonitoringRepository
from app.schemas.issue_monitoring import IssueCreate, IssueUpdate, IssueResponse, IssueObservationCreate, IssueObservationResponse, IssueObservationReview, IssueTransitionRequest, IssueTaskLinkCreate
from app.schemas.office_task import OfficeTaskResponse
from app.models import OfficeTask
from app.services.issue_monitoring import IssueMonitoringService
from app.services.audit import create_audit_log

router = APIRouter(prefix="/api/v1/issues", tags=["Issue Monitoring"])


def _service(db: Session):
    return IssueMonitoringService(IssueMonitoringRepository(db))


def _scope(item, user, resolver):
    require_scoped_access(
        user_id=user.id, resolver=resolver,
        requirement=ScopeRequirement(geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(item.constituency_id))),
    )


@router.get("", response_model=list[IssueResponse])
def list_issues(
    constituency_id: UUID | None = None,
    issue_status: str | None = Query(default=None, alias="status", pattern=r"^(new|triage|under_review|confirmed|action_required|monitoring|resolved|dismissed)$"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("issues.view")),
    resolver=Depends(get_scope_resolver),
):
    admin = has_scope_administration_bypass(user.id, resolver)
    grants = () if admin else resolve_scope_grants(user.id, resolver)
    return IssueMonitoringRepository(db).list_issues(
        grants=grants, super_admin=admin, constituency_id=constituency_id,
        status=issue_status, limit=limit, offset=offset,
    )


@router.post("", response_model=IssueResponse, status_code=status.HTTP_201_CREATED)
def create_issue(
    payload: IssueCreate, request: Request, db: Session = Depends(get_db),
    user: User = Depends(require_permission("issues.manage")),
    resolver=Depends(get_scope_resolver),
):
    if payload.classification != "internal":
        raise HTTPException(403, "Confidential/restricted issue classification is not enabled until policy approval")
    try:
        require_scoped_access(user_id=user.id, resolver=resolver, requirement=ScopeRequirement(
            geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(payload.constituency_id))))
        item = _service(db).create(payload, user.id)
        db.flush()
        create_audit_log(db=db, user_id=user.id, action="ISSUE_CREATED", module="ISSUE_MONITORING",
            record_id=str(item.id), description="Issue record created",
            ip_address=request.client.host if request.client else None,
            request_id=getattr(request.state, "request_id", None),
            user_agent=request.headers.get("user-agent"), event_category="ISSUE_MANAGEMENT",
            target_type="ISSUE", target_id=str(item.id),
            after_data={"constituency_id": str(item.constituency_id), "area_id": str(item.area_id) if item.area_id else None,
                        "status": item.status, "priority": item.priority, "classification": item.classification})
        db.commit()
        return item
    except Exception:
        db.rollback()
        raise


@router.get("/{issue_id}", response_model=IssueResponse)
def get_issue(issue_id: UUID, db: Session = Depends(get_db),
              user: User = Depends(require_permission("issues.view")),
              resolver=Depends(get_scope_resolver)):
    item = IssueMonitoringRepository(db).get(issue_id)
    if item is None: raise HTTPException(404, "Issue not found")
    _scope(item, user, resolver)
    return item


@router.patch("/{issue_id}", response_model=IssueResponse)
def update_issue(issue_id: UUID, payload: IssueUpdate, request: Request,
                 db: Session = Depends(get_db),
                 user: User = Depends(require_permission("issues.manage")),
                 resolver=Depends(get_scope_resolver)):
    try:
        repo = IssueMonitoringRepository(db)
        item = repo.get(issue_id, lock=True)
        if item is None: raise HTTPException(404, "Issue not found")
        _scope(item, user, resolver)
        if payload.classification is not None and payload.classification != "internal":
            raise HTTPException(403, "Confidential/restricted issue classification is not enabled until policy approval")
        before = {"status": item.status, "priority": item.priority, "version": item.version}
        item = _service(db).update(issue_id, payload, user.id)
        db.flush()
        create_audit_log(db=db, user_id=user.id, action="ISSUE_UPDATED", module="ISSUE_MONITORING",
            record_id=str(item.id), description="Issue metadata updated",
            ip_address=request.client.host if request.client else None,
            request_id=getattr(request.state, "request_id", None), user_agent=request.headers.get("user-agent"),
            event_category="ISSUE_MANAGEMENT", target_type="ISSUE", target_id=str(item.id),
            before_data=before, after_data={"status": item.status, "priority": item.priority, "version": item.version})
        db.commit()
        return item
    except Exception:
        db.rollback()
        raise


@router.get("/{issue_id}/observations", response_model=list[IssueObservationResponse])
def list_observations(issue_id: UUID, db: Session = Depends(get_db),
                      user: User = Depends(require_permission("issues.view")),
                      resolver=Depends(get_scope_resolver)):
    repo = IssueMonitoringRepository(db)
    item = repo.get(issue_id)
    if item is None: raise HTTPException(404, "Issue not found")
    _scope(item, user, resolver)
    return repo.observations(issue_id)


@router.post("/{issue_id}/observations", response_model=IssueObservationResponse, status_code=status.HTTP_201_CREATED)
def add_observation(issue_id: UUID, payload: IssueObservationCreate, request: Request,
                    db: Session = Depends(get_db),
                    user: User = Depends(require_permission("issues.manage")),
                    resolver=Depends(get_scope_resolver)):
    try:
        repo = IssueMonitoringRepository(db)
        item = repo.get(issue_id)
        if item is None: raise HTTPException(404, "Issue not found")
        _scope(item, user, resolver)
        if payload.source_type != "manual":
            raise HTTPException(422, "External evidence links are not enabled until source authorization integration is complete")
        observation = _service(db).add_observation(issue_id, payload, user.id)
        db.flush()
        create_audit_log(db=db, user_id=user.id, action="ISSUE_OBSERVATION_ADDED", module="ISSUE_MONITORING",
            record_id=str(observation.id), description="Issue observation added",
            ip_address=request.client.host if request.client else None,
            request_id=getattr(request.state, "request_id", None), user_agent=request.headers.get("user-agent"),
            event_category="ISSUE_MANAGEMENT", target_type="ISSUE", target_id=str(issue_id),
            after_data={"observation_kind": observation.observation_kind, "source_type": "manual"})
        db.commit()
        return observation
    except Exception:
        db.rollback()
        raise


@router.post("/{issue_id}/transition", response_model=IssueResponse)
def transition_issue(issue_id: UUID, payload: IssueTransitionRequest, request: Request,
                     db: Session = Depends(get_db),
                     user: User = Depends(require_permission("issues.review")),
                     resolver=Depends(get_scope_resolver)):
    try:
        repo = IssueMonitoringRepository(db)
        item = repo.get(issue_id, lock=True)
        if item is None: raise HTTPException(404, "Issue not found")
        _scope(item, user, resolver)
        item = _service(db).transition(issue_id, payload, user.id, getattr(request.state, "request_id", None))
        create_audit_log(db=db, user_id=user.id, action="ISSUE_STATUS_CHANGED", module="ISSUE_MONITORING",
            record_id=str(item.id), description="Issue status transition recorded",
            ip_address=request.client.host if request.client else None,
            request_id=getattr(request.state, "request_id", None), user_agent=request.headers.get("user-agent"),
            event_category="ISSUE_MANAGEMENT", target_type="ISSUE", target_id=str(item.id),
            after_data={"status": item.status, "version": item.version, "reason_code": payload.reason_code})
        db.commit()
        return item
    except Exception:
        db.rollback()
        raise


@router.post("/{issue_id}/observations/{observation_id}/review", response_model=IssueObservationResponse)
def review_observation(issue_id: UUID, observation_id: UUID, payload: IssueObservationReview, request: Request,
                       db: Session = Depends(get_db), user: User = Depends(require_permission("issues.review")),
                       resolver=Depends(get_scope_resolver)):
    try:
        repo=IssueMonitoringRepository(db); item=repo.get(issue_id)
        if item is None: raise HTTPException(404,"Issue not found")
        _scope(item,user,resolver)
        observation=_service(db).review_observation(issue_id,observation_id,payload,user.id)
        create_audit_log(db=db,user_id=user.id,action="ISSUE_OBSERVATION_REVIEWED",module="ISSUE_MONITORING",
            record_id=str(observation.id),description="Issue observation reviewed",
            ip_address=request.client.host if request.client else None,request_id=getattr(request.state,"request_id",None),
            user_agent=request.headers.get("user-agent"),event_category="ISSUE_MANAGEMENT",target_type="ISSUE",target_id=str(issue_id),
            after_data={"assessment":observation.assessment,"reason_code":payload.reason_code})
        db.commit(); return observation
    except Exception:
        db.rollback(); raise


@router.get("/{issue_id}/history")
def issue_history(issue_id: UUID, db: Session = Depends(get_db),
                  user: User = Depends(require_permission("issues.view")), resolver=Depends(get_scope_resolver)):
    repo=IssueMonitoringRepository(db); item=repo.get(issue_id)
    if item is None: raise HTTPException(404,"Issue not found")
    _scope(item,user,resolver)
    return repo.history(issue_id)


def _task_scope(task, user, resolver):
    requirement=ScopeRequirement(geography=GeographyScope(GeographyLevel.CONSTITUENCY,str(task.constituency_id)),organization=(OrganizationScope(OrganizationLevel.OFFICE,str(task.office_id)) if task.office_id else OrganizationScope(OrganizationLevel.DEPARTMENT,str(task.department_id)) if task.department_id else None))
    require_scoped_access(user_id=user.id,resolver=resolver,requirement=requirement)


@router.get("/{issue_id}/tasks",response_model=list[OfficeTaskResponse])
def list_issue_tasks(issue_id:UUID,db:Session=Depends(get_db),user:User=Depends(require_permission("issues.view")),task_user:User=Depends(require_permission("office_tasks.view")),resolver=Depends(get_scope_resolver)):
    repo=IssueMonitoringRepository(db); item=repo.get(issue_id)
    if item is None: raise HTTPException(404,"Issue not found")
    _scope(item,user,resolver)
    tasks=repo.linked_tasks(issue_id)
    for task in tasks:
        if task.constituency_id != item.constituency_id: raise HTTPException(409,"Linked task geography no longer matches issue")
        _task_scope(task,task_user,resolver)
    return tasks


@router.post("/{issue_id}/tasks",response_model=OfficeTaskResponse,status_code=status.HTTP_201_CREATED)
def link_issue_task(issue_id:UUID,payload:IssueTaskLinkCreate,request:Request,db:Session=Depends(get_db),user:User=Depends(require_permission("issues.manage")),task_user:User=Depends(require_permission("office_tasks.view")),resolver=Depends(get_scope_resolver)):
    try:
        repo=IssueMonitoringRepository(db); item=repo.get(issue_id,lock=True); task=db.get(OfficeTask,payload.task_id)
        if item is None: raise HTTPException(404,"Issue not found")
        if task is None: raise HTTPException(404,"Office task not found")
        _scope(item,user,resolver); _task_scope(task,task_user,resolver)
        if task.constituency_id != item.constituency_id: raise HTTPException(422,"Issue and task must belong to the same constituency")
        if repo.task_link(issue_id,task.id) is not None: raise HTTPException(409,"Task is already linked to this issue")
        repo.add_task_link(issue_id,task.id,user.id)
        create_audit_log(db=db,user_id=user.id,action="ISSUE_TASK_LINKED",module="ISSUE_MONITORING",record_id=str(issue_id),description="Existing office task linked to issue",ip_address=request.client.host if request.client else None,request_id=getattr(request.state,"request_id",None),user_agent=request.headers.get("user-agent"),event_category="ISSUE_MANAGEMENT",target_type="ISSUE",target_id=str(issue_id),after_data={"task_id":str(task.id)})
        db.commit(); return task
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409,"Task is already linked to this issue") from exc
    except Exception:
        db.rollback(); raise
