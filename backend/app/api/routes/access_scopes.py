from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.permissions import require_permission
from app.db.session import get_db
from app.models import User
from app.repositories.access_scopes import AccessScopeRepository
from app.schemas.access_scope import (
    ScopeAssignmentCreate,
    ScopeAssignmentResponse,
    ScopeAssignmentUpdate,
)
from app.services.access_scopes import AccessScopeService
from app.services.audit import create_audit_log


router = APIRouter(prefix="/api/v1/access-scopes", tags=["Access Scopes"])


def get_service(db: Session = Depends(get_db)):
    return AccessScopeService(AccessScopeRepository(db))


def _record_assignment_audit(
    db: Session,
    request: Request,
    actor: User,
    action: str,
    assignment,
    before_data: dict | None = None,
    after_data: dict | None = None,
):
    target_id = str(assignment.id)
    create_audit_log(
        db=db,
        user_id=actor.id,
        action=action,
        module="ACCESS_CONTROL",
        record_id=target_id,
        description="User access scope assignment changed",
        ip_address=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
        user_agent=(request.headers.get("user-agent") or "")[:500] or None,
        event_category="ACCESS_SCOPE_MANAGEMENT",
        target_type="USER_SCOPE_ASSIGNMENT",
        target_id=target_id,
        before_data=before_data,
        after_data=after_data,
        event_metadata={"subject_user_id": str(assignment.user_id)},
    )


def _scope_snapshot(assignment) -> dict:
    return {
        "geography_level": assignment.geography_level,
        "constituency_id": str(assignment.constituency_id) if assignment.constituency_id else None,
        "geography_name": assignment.geography_name,
        "organization_level": assignment.organization_level,
        "department_id": str(assignment.department_id) if assignment.department_id else None,
        "office_id": str(assignment.office_id) if assignment.office_id else None,
        "expires_at": assignment.expires_at.isoformat() if assignment.expires_at else None,
        "revoked_at": assignment.revoked_at.isoformat() if assignment.revoked_at else None,
    }


@router.get(
    "/users/{user_id}",
    response_model=list[ScopeAssignmentResponse],
)
def list_user_scope_assignments(
    user_id: UUID,
    include_inactive: bool = Query(default=False),
    service: AccessScopeService = Depends(get_service),
    _actor: User = Depends(require_permission("access_scopes.view")),
):
    return service.list_for_user(user_id, include_inactive)


@router.post(
    "/users/{user_id}",
    response_model=ScopeAssignmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def grant_user_scope(
    user_id: UUID,
    payload: ScopeAssignmentCreate,
    request: Request,
    db: Session = Depends(get_db),
    service: AccessScopeService = Depends(get_service),
    actor: User = Depends(require_permission("access_scopes.manage")),
):
    try:
        assignment = service.grant(user_id, payload, actor.id)
        _record_assignment_audit(
            db,
            request,
            actor,
            "ACCESS_SCOPE_GRANTED",
            assignment,
            after_data=_scope_snapshot(assignment),
        )
        db.commit()
        return assignment
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Scope assignment conflicts with an existing grant") from exc
    except Exception:
        db.rollback()
        raise


@router.patch(
    "/assignments/{assignment_id}",
    response_model=ScopeAssignmentResponse,
)
def update_scope_assignment(
    assignment_id: UUID,
    payload: ScopeAssignmentUpdate,
    request: Request,
    db: Session = Depends(get_db),
    service: AccessScopeService = Depends(get_service),
    actor: User = Depends(require_permission("access_scopes.manage")),
):
    try:
        current = service.repository.get_for_update(assignment_id)
        if current is None or current.revoked_at is not None:
            raise HTTPException(status_code=404, detail="Active assignment not found")
        before = _scope_snapshot(current)
        assignment = service.update_expiry(assignment_id, payload.expires_at, actor.id)
        _record_assignment_audit(
            db,
            request,
            actor,
            "ACCESS_SCOPE_UPDATED",
            assignment,
            before_data=before,
            after_data=_scope_snapshot(assignment),
        )
        db.commit()
        return assignment
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Scope assignment conflicts with an existing grant") from exc
    except Exception:
        db.rollback()
        raise


@router.post(
    "/assignments/{assignment_id}/revoke",
    response_model=ScopeAssignmentResponse,
)
def revoke_scope_assignment(
    assignment_id: UUID,
    request: Request,
    db: Session = Depends(get_db),
    service: AccessScopeService = Depends(get_service),
    actor: User = Depends(require_permission("access_scopes.manage")),
):
    try:
        current = service.repository.get_for_update(assignment_id)
        if current is None or current.revoked_at is not None:
            raise HTTPException(status_code=404, detail="Active assignment not found")
        before = _scope_snapshot(current)
        assignment = service.revoke(assignment_id, actor.id)
        _record_assignment_audit(
            db,
            request,
            actor,
            "ACCESS_SCOPE_REVOKED",
            assignment,
            before_data=before,
            after_data=_scope_snapshot(assignment),
        )
        db.commit()
        return assignment
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Scope assignment conflicts with an existing grant") from exc
    except Exception:
        db.rollback()
        raise
