from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.core.permissions import require_permission
from app.core.access_scope import (
    GeographyLevel, GeographyScope, OrganizationLevel, OrganizationScope,
    ScopeRequirement, scope_matches,
)
from app.core.scope_authorization import (
    get_scope_resolver, has_scope_administration_bypass,
    require_scoped_access, resolve_scope_grants,
)
from app.db.session import get_db
from app.models import User
from app.repositories.department import DepartmentRepository
from app.schemas.department import (
    DepartmentCreate,
    DepartmentOfficeCreate,
    DepartmentOfficeResponse,
    DepartmentOfficeUpdate,
    DepartmentResponse,
    DepartmentUpdate,
)
from app.services.audit import create_audit_log
from app.services.department import DepartmentService
from app.services.permissions import user_has_permission, user_is_super_admin

router = APIRouter(prefix="/api/v1/departments", tags=["Departments"])


def get_service(db: Session = Depends(get_db)):
    return DepartmentService(DepartmentRepository(db))


@router.get("", response_model=list[DepartmentResponse])
def list_departments(
    include_inactive: bool = Query(default=False),
    service: DepartmentService = Depends(get_service),
    current_user: User = Depends(require_permission("departments.view")),
    scope_resolver=Depends(get_scope_resolver),
):
    if has_scope_administration_bypass(current_user.id, scope_resolver):
        return service.list(include_inactive)
    grants = resolve_scope_grants(current_user.id, scope_resolver)
    if not any(grant.geography is None and grant.organization is not None
               and grant.organization.level is OrganizationLevel.DEPARTMENT for grant in grants):
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="Access denied")
    return [item for item in service.list(include_inactive) if scope_matches(
        ScopeRequirement(organization=OrganizationScope(OrganizationLevel.DEPARTMENT, str(item.id))), grants
    )]


@router.get("/offices", response_model=list[DepartmentOfficeResponse])
def list_department_offices(
    constituency_id: UUID,
    include_inactive: bool = Query(default=False),
    db: Session = Depends(get_db),
    service: DepartmentService = Depends(get_service),
    current_user: User = Depends(require_permission("departments.view")),
    scope_resolver=Depends(get_scope_resolver),
):
    if include_inactive and not (
        user_is_super_admin(db, current_user.id)
        or user_has_permission(db, current_user.id, "departments.manage")
    ):
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="You do not have permission to view inactive department offices.")
    if has_scope_administration_bypass(current_user.id, scope_resolver):
        return service.list_offices(constituency_id, include_inactive)
    grants = resolve_scope_grants(current_user.id, scope_resolver)
    applicable = [grant for grant in grants if grant.geography == GeographyScope(
        GeographyLevel.CONSTITUENCY, str(constituency_id)
    ) and grant.organization is not None and grant.organization.level is OrganizationLevel.OFFICE]
    if not applicable:
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="Access denied")
    items = service.list_offices(constituency_id, include_inactive)
    return [item for item in items if scope_matches(ScopeRequirement(
        geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(item.constituency_id)),
        organization=OrganizationScope(OrganizationLevel.OFFICE, str(item.id)),
    ), grants)]


@router.post("/offices", response_model=DepartmentOfficeResponse, status_code=status.HTTP_201_CREATED)
def create_department_office(
    payload: DepartmentOfficeCreate,
    request: Request,
    db: Session = Depends(get_db),
    service: DepartmentService = Depends(get_service),
    current_user: User = Depends(require_permission("departments.manage")),
    scope_resolver=Depends(get_scope_resolver),
):
    try:
        require_scoped_access(user_id=current_user.id, resolver=scope_resolver, requirement=ScopeRequirement(
            geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(payload.constituency_id)),
            organization=OrganizationScope(OrganizationLevel.DEPARTMENT, str(payload.department_id)),
        ))
        office = service.create_office(payload)
        db.flush()
        create_audit_log(
            db=db,
            user_id=current_user.id,
            action="DEPARTMENT_OFFICE_CREATED",
            module="COORDINATION",
            record_id=str(office.id),
            description="Department office created",
            ip_address=request.client.host if request.client else None,
            request_id=getattr(request.state, "request_id", None),
            user_agent=request.headers.get("user-agent"),
            event_category="DEPARTMENT_MANAGEMENT",
            target_type="DEPARTMENT_OFFICE",
            target_id=str(office.id),
            after_data={
                "department_id": str(office.department_id),
                "constituency_id": str(office.constituency_id),
                "area_id": str(office.area_id) if office.area_id else None,
                "name_en": office.name_en,
            },
        )
        db.commit()
        return office
    except Exception:
        db.rollback()
        raise


@router.patch("/offices/{office_id}", response_model=DepartmentOfficeResponse)
def update_department_office(
    office_id: UUID,
    payload: DepartmentOfficeUpdate,
    request: Request,
    db: Session = Depends(get_db),
    service: DepartmentService = Depends(get_service),
    current_user: User = Depends(require_permission("departments.manage")),
    scope_resolver=Depends(get_scope_resolver),
):
    try:
        office = service.get_office(office_id)
        require_scoped_access(
            user_id=current_user.id,
            resolver=scope_resolver,
            requirement=ScopeRequirement(
                geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(office.constituency_id)),
                organization=OrganizationScope(OrganizationLevel.OFFICE, str(office.id)),
            ),
        )
        before = {
            "department_id": str(office.department_id),
            "constituency_id": str(office.constituency_id),
            "area_id": str(office.area_id) if office.area_id else None,
            "name_en": office.name_en,
            "is_active": office.is_active,
        }
        updated = service.update_office(office_id, payload)
        db.flush()
        changes = payload.model_dump(exclude_unset=True)
        after = {**before, **changes}
        create_audit_log(
            db=db,
            user_id=current_user.id,
            action="DEPARTMENT_OFFICE_UPDATED",
            module="COORDINATION",
            record_id=str(updated.id),
            description="Department office metadata or activation status updated",
            ip_address=request.client.host if request.client else None,
            request_id=getattr(request.state, "request_id", None),
            user_agent=request.headers.get("user-agent"),
            event_category="DEPARTMENT_MANAGEMENT",
            target_type="DEPARTMENT_OFFICE",
            target_id=str(updated.id),
            before_data=before,
            after_data=after,
        )
        db.commit()
        return updated
    except Exception:
        db.rollback()
        raise


@router.get("/{department_id}", response_model=DepartmentResponse)
def get_department(
    department_id: UUID,
    service: DepartmentService = Depends(get_service),
    current_user: User = Depends(require_permission("departments.view")),
    scope_resolver=Depends(get_scope_resolver),
):
    require_scoped_access(user_id=current_user.id, resolver=scope_resolver, requirement=ScopeRequirement(
        organization=OrganizationScope(OrganizationLevel.DEPARTMENT, str(department_id))))
    return service.get(department_id)


@router.post("", response_model=DepartmentResponse, status_code=status.HTTP_201_CREATED)
def create_department(
    payload: DepartmentCreate,
    request: Request,
    db: Session = Depends(get_db),
    service: DepartmentService = Depends(get_service),
    current_user: User = Depends(require_permission("departments.manage")),
):
    try:
        department = service.create(payload)
        db.flush()
        create_audit_log(
            db=db,
            user_id=current_user.id,
            action="DEPARTMENT_CREATED",
            module="COORDINATION",
            record_id=str(department.id),
            description="Department directory entry created",
            ip_address=request.client.host if request.client else None,
            request_id=getattr(request.state, "request_id", None),
            user_agent=request.headers.get("user-agent"),
            event_category="DEPARTMENT_MANAGEMENT",
            target_type="DEPARTMENT",
            target_id=str(department.id),
            after_data={
                "code": department.code,
                "name_en": department.name_en,
                "name_mr": department.name_mr,
                "name_hi": department.name_hi,
                "department_type": department.department_type,
                "parent_id": str(department.parent_id) if department.parent_id else None,
            },
        )
        db.commit()
        return department
    except Exception:
        db.rollback()
        raise


@router.patch("/{department_id}", response_model=DepartmentResponse)
def update_department(
    department_id: UUID,
    payload: DepartmentUpdate,
    request: Request,
    db: Session = Depends(get_db),
    service: DepartmentService = Depends(get_service),
    current_user: User = Depends(require_permission("departments.manage")),
    scope_resolver=Depends(get_scope_resolver),
):
    try:
        require_scoped_access(user_id=current_user.id, resolver=scope_resolver, requirement=ScopeRequirement(
            organization=OrganizationScope(OrganizationLevel.DEPARTMENT, str(department_id))))
        department = service.get(department_id)
        before = {
            "name_en": department.name_en,
            "name_mr": department.name_mr,
            "name_hi": department.name_hi,
            "department_type": department.department_type,
            "parent_id": str(department.parent_id) if department.parent_id else None,
            "description": department.description,
            "is_active": department.is_active,
        }
        department = service.update(department_id, payload)
        db.flush()
        after = {
            **before,
            **{
                key: str(value) if key == "parent_id" and value else value
                for key, value in payload.model_dump(exclude_unset=True).items()
            },
        }
        create_audit_log(
            db=db,
            user_id=current_user.id,
            action="DEPARTMENT_UPDATED",
            module="COORDINATION",
            record_id=str(department.id),
            description="Department directory entry updated",
            ip_address=request.client.host if request.client else None,
            request_id=getattr(request.state, "request_id", None),
            user_agent=request.headers.get("user-agent"),
            event_category="DEPARTMENT_MANAGEMENT",
            target_type="DEPARTMENT",
            target_id=str(department.id),
            before_data=before,
            after_data=after,
        )
        db.commit()
        return department
    except Exception:
        db.rollback()
        raise
