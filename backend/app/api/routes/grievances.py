from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.permissions import require_permission
from app.core.access_scope import (
    DataClassification, GeographyLevel, GeographyScope, OrganizationLevel,
    OrganizationScope, ScopeRequirement,
)
from app.core.scope_authorization import (
    get_scope_resolver, has_scope_administration_bypass,
    require_scoped_access, resolve_scope_grants,
)
from app.db.session import get_db
from app.models import User
from app.repositories.grievance import GrievanceRepository
from app.schemas.grievance import (
    GrievanceContactResponse,
    GrievanceContentResponse,
    GrievanceCreate,
    GrievanceResponse,
    GrievanceUpdate,
)
from app.services.audit import create_audit_log
from app.services.grievance import GrievanceService

router = APIRouter(prefix="/api/v1/grievances", tags=["Grievances"])


def get_service(db: Session = Depends(get_db)):
    return GrievanceService(GrievanceRepository(db))


def _audit_access(db: Session, request: Request, user: User, item, action: str, description: str):
    create_audit_log(
        db=db,
        user_id=user.id,
        action=action,
        module="GRIEVANCES",
        record_id=str(item.id),
        description=description,
        ip_address=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
        user_agent=request.headers.get("user-agent"),
        event_category="GRIEVANCE_DATA_ACCESS",
        target_type="GRIEVANCE",
        target_id=str(item.id),
        event_metadata={"reference_code": item.reference_code},
    )


@router.get("", response_model=list[GrievanceResponse])
def list_grievances(
    constituency_id: UUID | None = None,
    case_status: str | None = Query(default=None, alias="status", pattern=r"^(submitted|triaged|in_progress|waiting_on_department|resolved|closed|rejected)$"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    service: GrievanceService = Depends(get_service),
    current_user: User = Depends(require_permission("grievances.view")),
    scope_resolver=Depends(get_scope_resolver),
):
    if has_scope_administration_bypass(
        current_user.id, scope_resolver, DataClassification.GRIEVANCE_CASE
    ):
        return service.list_for_super_admin(current_user.id, constituency_id, case_status, limit, offset)
    grants = resolve_scope_grants(current_user.id, scope_resolver)
    try:
        items = service.list_scoped(grants, current_user.id, constituency_id, case_status, limit, offset)
    except SQLAlchemyError as exc:
        from fastapi import HTTPException
        raise HTTPException(status_code=503, detail="Access scope service unavailable") from exc
    if items is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="Access denied")
    return items


@router.post("", response_model=GrievanceResponse, status_code=status.HTTP_201_CREATED)
def create_grievance(
    payload: GrievanceCreate,
    request: Request,
    db: Session = Depends(get_db),
    service: GrievanceService = Depends(get_service),
    current_user: User = Depends(require_permission("grievances.manage")),
    scope_resolver=Depends(get_scope_resolver),
):
    try:
        require_scoped_access(user_id=current_user.id, resolver=scope_resolver, requirement=ScopeRequirement(
            geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(payload.constituency_id)),
            organization=(OrganizationScope(OrganizationLevel.DEPARTMENT, str(payload.department_id))
                          if payload.department_id else None),
        ))
        item = service.create(payload, current_user.id)
        db.flush()
        create_audit_log(
            db=db,
            user_id=current_user.id,
            action="GRIEVANCE_CREATED",
            module="GRIEVANCES",
            record_id=str(item.id),
            description="Grievance record created",
            ip_address=request.client.host if request.client else None,
            request_id=getattr(request.state, "request_id", None),
            user_agent=request.headers.get("user-agent"),
            event_category="GRIEVANCE_MANAGEMENT",
            target_type="GRIEVANCE",
            target_id=str(item.id),
            after_data={
                "reference_code": item.reference_code,
                "constituency_id": str(item.constituency_id),
                "area_id": str(item.area_id) if item.area_id else None,
                "department_id": str(item.department_id) if item.department_id else None,
                "assigned_to_id": str(item.assigned_to_id) if item.assigned_to_id else None,
                "category": item.category,
                "priority": item.priority,
                "status": item.status,
                "language": item.language,
                "channel": item.channel,
            },
        )
        db.commit()
        return item
    except Exception:
        db.rollback()
        raise


@router.get("/{grievance_id}", response_model=GrievanceResponse)
def get_grievance(
    grievance_id: UUID,
    service: GrievanceService = Depends(get_service),
    current_user: User = Depends(require_permission("grievances.view")),
    scope_resolver=Depends(get_scope_resolver),
):
    item = service.get(grievance_id)
    _require_grievance_scope(item, current_user, scope_resolver, DataClassification.GRIEVANCE_CASE, {"grievances.view"})
    return item


@router.get("/{grievance_id}/contact", response_model=GrievanceContactResponse)
def get_grievance_contact(
    grievance_id: UUID,
    request: Request,
    db: Session = Depends(get_db),
    service: GrievanceService = Depends(get_service),
    _viewer: User = Depends(require_permission("grievances.view")),
    current_user: User = Depends(require_permission("grievances.contact.view")),
    scope_resolver=Depends(get_scope_resolver),
):
    try:
        item = service.get(grievance_id)
        _require_grievance_scope(item, current_user, scope_resolver, DataClassification.GRIEVANCE_CONTACT,
                                 {"grievances.view", "grievances.contact.view"})
        contact = service.read_contact(item)
        _audit_access(db, request, current_user, item, "GRIEVANCE_CONTACT_VIEWED", "Protected citizen contact details viewed")
        db.commit()
        return contact
    except Exception:
        db.rollback()
        raise


@router.get("/{grievance_id}/content", response_model=GrievanceContentResponse)
def get_grievance_content(
    grievance_id: UUID,
    request: Request,
    db: Session = Depends(get_db),
    service: GrievanceService = Depends(get_service),
    _viewer: User = Depends(require_permission("grievances.view")),
    current_user: User = Depends(require_permission("grievances.content.view")),
    scope_resolver=Depends(get_scope_resolver),
):
    try:
        item = service.get(grievance_id)
        _require_grievance_scope(item, current_user, scope_resolver, DataClassification.GRIEVANCE_NARRATIVE,
                                 {"grievances.view", "grievances.content.view"})
        content = service.read_content(item)
        _audit_access(db, request, current_user, item, "GRIEVANCE_CONTENT_VIEWED", "Protected grievance case content viewed")
        db.commit()
        return content
    except Exception:
        db.rollback()
        raise


@router.patch("/{grievance_id}", response_model=GrievanceResponse)
def update_grievance(
    grievance_id: UUID,
    payload: GrievanceUpdate,
    request: Request,
    db: Session = Depends(get_db),
    service: GrievanceService = Depends(get_service),
    current_user: User = Depends(require_permission("grievances.manage")),
    scope_resolver=Depends(get_scope_resolver),
):
    try:
        item = service.get_for_update(grievance_id)
        _require_grievance_scope(item, current_user, scope_resolver, DataClassification.GRIEVANCE_CASE,
                                 {"grievances.manage"})
        before = {
            "status": item.status,
            "priority": item.priority,
            "department_id": str(item.department_id) if item.department_id else None,
            "assigned_to_id": str(item.assigned_to_id) if item.assigned_to_id else None,
            "resolution_present": bool(item.resolution_encrypted),
        }
        item = service.update(grievance_id, payload)
        db.flush()
        after = {
            "status": item.status,
            "priority": item.priority,
            "department_id": str(item.department_id) if item.department_id else None,
            "assigned_to_id": str(item.assigned_to_id) if item.assigned_to_id else None,
            "resolution_present": bool(item.resolution_encrypted),
        }
        resolution_changed = (
            "resolution_summary" in payload.model_fields_set
            or (
                before["status"] in {"resolved", "closed", "rejected"}
                and item.status in {"in_progress", "triaged"}
            )
        )
        create_audit_log(
            db=db,
            user_id=current_user.id,
            action="GRIEVANCE_UPDATED",
            module="GRIEVANCES",
            record_id=str(item.id),
            description="Grievance workflow updated",
            ip_address=request.client.host if request.client else None,
            request_id=getattr(request.state, "request_id", None),
            user_agent=request.headers.get("user-agent"),
            event_category="GRIEVANCE_MANAGEMENT",
            target_type="GRIEVANCE",
            target_id=str(item.id),
            before_data=before,
            after_data=after,
            event_metadata={"resolution_changed": resolution_changed},
        )
        db.commit()
        return item
    except Exception:
        db.rollback()
        raise


def _require_grievance_scope(item, user, resolver, classification, permissions):
    requirement = ScopeRequirement(
        geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(item.constituency_id)),
        organization=(OrganizationScope(OrganizationLevel.DEPARTMENT, str(item.department_id))
                      if item.department_id else None),
        record_id=str(item.id),
        record_assignment_required=item.assigned_to_id is not None,
    )
    require_scoped_access(
        user_id=user.id,
        resolver=resolver,
        requirement=requirement,
        classification=classification,
        classification_permissions=frozenset(permissions),
        resource_type="grievance",
    )
