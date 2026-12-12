from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.core.permissions import require_permission
from app.core.access_scope import GeographyLevel, GeographyScope, ScopeRequirement, scope_matches
from app.core.scope_authorization import (
    get_scope_resolver, has_scope_administration_bypass,
    require_scoped_access, resolve_scope_grants,
)
from app.db.session import get_db
from app.models import User
from app.repositories.constituency import ConstituencyRepository
from app.services.constituency import ConstituencyService
from app.schemas.constituency import (
    ConstituencyCreate,
    ConstituencyUpdate,
    ConstituencyResponse,
    AreaCreate,
    AreaResponse,
)
from app.services.audit import create_audit_log

router = APIRouter(prefix="/api/v1/constituencies", tags=["Constituency"])


def get_service(db: Session = Depends(get_db)):
    return ConstituencyService(ConstituencyRepository(db))


def _record_constituency_audit(
    db: Session,
    request: Request,
    user: User,
    action: str,
    target_type: str,
    target_id: str,
    description: str,
    before_data: dict | None = None,
    after_data: dict | None = None,
):
    client_ip = request.client.host if request.client else None
    request_id = getattr(request.state, "request_id", None)
    user_agent = request.headers.get("user-agent")

    create_audit_log(
        db=db,
        user_id=user.id,
        action=action,
        module="CONSTITUENCY",
        record_id=target_id,
        description=description,
        ip_address=client_ip,
        request_id=request_id,
        user_agent=user_agent,
        event_category="CONSTITUENCY_MANAGEMENT",
        severity="INFO",
        outcome="SUCCESS",
        target_type=target_type,
        target_id=target_id,
        before_data=before_data,
        after_data=after_data,
    )


def _commit_or_rollback(db: Session):
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise


@router.get("", response_model=list[ConstituencyResponse])
def list_constituencies(
    service: ConstituencyService = Depends(get_service),
    current_user: User = Depends(require_permission("constituency.view")),
    scope_resolver=Depends(get_scope_resolver),
):
    if has_scope_administration_bypass(current_user.id, scope_resolver):
        return service.list()
    grants = resolve_scope_grants(current_user.id, scope_resolver)
    if not any(grant.geography is not None and grant.geography.level is GeographyLevel.CONSTITUENCY
               and grant.organization is None for grant in grants):
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="Access denied")
    return [item for item in service.list() if scope_matches(
        ScopeRequirement(geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(item.id))), grants
    )]


@router.post("", response_model=ConstituencyResponse, status_code=status.HTTP_201_CREATED)
def create_constituency(
    payload: ConstituencyCreate,
    request: Request,
    db: Session = Depends(get_db),
    service: ConstituencyService = Depends(get_service),
    current_user: User = Depends(require_permission("constituency.manage")),
):
    try:
        item = service.create(payload, current_user.id)
        db.flush()

        _record_constituency_audit(
            db=db,
            request=request,
            user=current_user,
            action="CONSTITUENCY_CREATED",
            target_type="CONSTITUENCY",
            target_id=str(item.id),
            description="Constituency created",
            after_data={
                "name": item.name,
                "code": item.code,
                "district": item.district,
                "state": item.state,
                "is_active": item.is_active,
            },
        )

        _commit_or_rollback(db)
        return item
    except Exception:
        db.rollback()
        raise


@router.get("/{constituency_id}", response_model=ConstituencyResponse)
def get_constituency(
    constituency_id: UUID,
    service: ConstituencyService = Depends(get_service),
    current_user: User = Depends(require_permission("constituency.view")),
    scope_resolver=Depends(get_scope_resolver),
):
    require_scoped_access(user_id=current_user.id, resolver=scope_resolver, requirement=ScopeRequirement(
        geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(constituency_id))))
    return service.get(constituency_id)


@router.patch("/{constituency_id}", response_model=ConstituencyResponse)
def update_constituency(
    constituency_id: UUID,
    payload: ConstituencyUpdate,
    request: Request,
    db: Session = Depends(get_db),
    service: ConstituencyService = Depends(get_service),
    current_user: User = Depends(require_permission("constituency.manage")),
    scope_resolver=Depends(get_scope_resolver),
):
    try:
        require_scoped_access(user_id=current_user.id, resolver=scope_resolver, requirement=ScopeRequirement(
            geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(constituency_id))))
        item = service.get(constituency_id)

        before_data = {
            "name": item.name,
            "district": item.district,
            "state": item.state,
            "description": item.description,
            "is_active": item.is_active,
        }

        item = service.update(constituency_id, payload, current_user.id)
        db.flush()

        after_data = {
            "name": item.name,
            "district": item.district,
            "state": item.state,
            "description": item.description,
            "is_active": item.is_active,
        }

        _record_constituency_audit(
            db=db,
            request=request,
            user=current_user,
            action="CONSTITUENCY_UPDATED",
            target_type="CONSTITUENCY",
            target_id=str(item.id),
            description="Constituency updated",
            before_data=before_data,
            after_data=after_data,
        )

        _commit_or_rollback(db)
        return item
    except Exception:
        db.rollback()
        raise


@router.get("/{constituency_id}/areas", response_model=list[AreaResponse])
def list_areas(
    constituency_id: UUID,
    service: ConstituencyService = Depends(get_service),
    current_user: User = Depends(require_permission("constituency.view")),
    scope_resolver=Depends(get_scope_resolver),
):
    require_scoped_access(user_id=current_user.id, resolver=scope_resolver, requirement=ScopeRequirement(
        geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(constituency_id))))
    return service.list_areas(constituency_id)


@router.post("/areas", response_model=AreaResponse, status_code=status.HTTP_201_CREATED)
def create_area(
    payload: AreaCreate,
    request: Request,
    db: Session = Depends(get_db),
    service: ConstituencyService = Depends(get_service),
    current_user: User = Depends(require_permission("constituency.manage")),
    scope_resolver=Depends(get_scope_resolver),
):
    try:
        require_scoped_access(user_id=current_user.id, resolver=scope_resolver, requirement=ScopeRequirement(
            geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(payload.constituency_id))))
        item = service.create_area(payload, current_user.id)
        db.flush()

        _record_constituency_audit(
            db=db,
            request=request,
            user=current_user,
            action="CONSTITUENCY_AREA_CREATED",
            target_type="CONSTITUENCY_AREA",
            target_id=str(item.id),
            description="Constituency area created",
            after_data={
                "constituency_id": str(item.constituency_id),
                "name": item.name,
                "code": item.code,
                "area_type": item.area_type,
                "parent_id": str(item.parent_id) if item.parent_id else None,
            },
        )

        _commit_or_rollback(db)
        return item
    except Exception:
        db.rollback()
        raise
