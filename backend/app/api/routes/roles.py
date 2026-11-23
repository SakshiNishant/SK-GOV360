
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.permissions import require_permission
from app.db.session import get_db
from app.models import Permission, Role, RolePermission, User
from app.schemas.role import (
    PermissionResponse,
    RoleCreate,
    RolePermissionResponse,
    RolePermissionUpdate,
    RoleResponse,
    RoleUpdate,
)
from app.services.audit import create_audit_log
from app.services.permissions import user_is_super_admin


router = APIRouter(
    prefix="/api/v1/roles",
    tags=["Role Management"],
)


def _require_super_admin(db: Session, current_user: User) -> None:
    if not user_is_super_admin(db, current_user.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Super Admin can manage roles and permissions",
        )


def _get_role_or_404(db: Session, role_id: int) -> Role:
    role = db.get(Role, role_id)

    if role is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Role not found",
        )

    return role


def _protect_super_admin(role: Role) -> None:
    if role.name.casefold() == "super admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Super Admin role is protected and cannot be modified",
        )


def _request_metadata(http_request: Request) -> dict:
    return {
        "ip_address": (
            http_request.client.host
            if http_request.client
            else None
        ),
        "request_id": getattr(
            http_request.state,
            "request_id",
            None,
        ),
        "user_agent": (
            http_request.headers.get("user-agent") or ""
        )[:500] or None,
    }


def _get_role_permission_codes(
    db: Session,
    role_id: int,
) -> list[str]:
    statement = (
        select(Permission.code)
        .join(
            RolePermission,
            RolePermission.permission_id == Permission.id,
        )
        .where(RolePermission.role_id == role_id)
        .order_by(Permission.code)
    )

    return list(db.execute(statement).scalars().all())


def _audit_role_change(
    db: Session,
    current_user: User,
    http_request: Request,
    action: str,
    role: Role,
    description: str,
    before_data: dict | None = None,
    after_data: dict | None = None,
    severity: str = "INFO",
):
    metadata = _request_metadata(http_request)

    return create_audit_log(
        db=db,
        user_id=current_user.id,
        action=action,
        module="ROLE_MANAGEMENT",
        record_id=str(role.id),
        description=description,
        ip_address=metadata["ip_address"],
        request_id=metadata["request_id"],
        user_agent=metadata["user_agent"],
        event_category="ROLE_MANAGEMENT",
        severity=severity,
        outcome="SUCCESS",
        target_type="ROLE",
        target_id=str(role.id),
        before_data=before_data,
        after_data=after_data,
    )


# ---------------------------------------------------------
# LIST ROLES
# ---------------------------------------------------------

@router.get("/", response_model=list[RoleResponse])
def list_roles(
    current_user: User = Depends(require_permission("roles.view")),
    db: Session = Depends(get_db),
):
    statement = select(Role).order_by(Role.id)

    return db.execute(statement).scalars().all()


# ---------------------------------------------------------
# LIST PERMISSIONS
# ---------------------------------------------------------

@router.get(
    "/permissions",
    response_model=list[PermissionResponse],
)
def list_permissions(
    current_user: User = Depends(require_permission("roles.view")),
    db: Session = Depends(get_db),
):
    statement = select(Permission).order_by(Permission.id)

    return db.execute(statement).scalars().all()


# ---------------------------------------------------------
# CREATE ROLE
# ---------------------------------------------------------

@router.post(
    "/",
    response_model=RoleResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_role(
    request: RoleCreate,
    http_request: Request,
    current_user: User = Depends(require_permission("roles.manage")),
    db: Session = Depends(get_db),
):
    _require_super_admin(db, current_user)

    role_name = request.name.strip()

    if role_name.casefold() == "super admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Super Admin role cannot be created through this API",
        )

    role = Role(
        name=role_name,
        description=request.description,
        is_system_role=False,
    )

    try:
        db.add(role)
        db.flush()

        _audit_role_change(
            db=db,
            current_user=current_user,
            http_request=http_request,
            action="CREATE_ROLE",
            role=role,
            description=f"Created role: {role.name}",
            after_data={
                "name": role.name,
                "description": role.description,
                "is_system_role": False,
                "permission_codes": [],
            },
        )

        db.commit()
        db.refresh(role)

        return role

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A role with this name already exists",
        )


# ---------------------------------------------------------
# GET ROLE DETAILS
# ---------------------------------------------------------

@router.get(
    "/{role_id}",
    response_model=RoleResponse,
)
def get_role(
    role_id: int,
    current_user: User = Depends(require_permission("roles.view")),
    db: Session = Depends(get_db),
):
    return _get_role_or_404(db, role_id)


# ---------------------------------------------------------
# UPDATE ROLE
# ---------------------------------------------------------

@router.patch(
    "/{role_id}",
    response_model=RoleResponse,
)
def update_role(
    role_id: int,
    request: RoleUpdate,
    http_request: Request,
    current_user: User = Depends(require_permission("roles.manage")),
    db: Session = Depends(get_db),
):
    _require_super_admin(db, current_user)

    role = _get_role_or_404(db, role_id)

    _protect_super_admin(role)

    changes = request.model_dump(exclude_unset=True)

    if not changes:
        return role

    if role.is_system_role and "name" in changes:
        if changes["name"] != role.name:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="System role names cannot be changed",
            )

    old_data = {
        "name": role.name,
        "description": role.description,
    }

    changed = False

    if "name" in changes and changes["name"] is not None:
        new_name = changes["name"].strip()

        if new_name.casefold() == "super admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Super Admin role name is protected",
            )

        if new_name != role.name:
            role.name = new_name
            changed = True

    if "description" in changes:
        if changes["description"] != role.description:
            role.description = changes["description"]
            changed = True

    if not changed:
        return role

    try:
        _audit_role_change(
            db=db,
            current_user=current_user,
            http_request=http_request,
            action="UPDATE_ROLE",
            role=role,
            description=f"Updated role: {role.name}",
            before_data=old_data,
            after_data={
                "name": role.name,
                "description": role.description,
            },
        )

        db.commit()
        db.refresh(role)

        return role

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A role with this name already exists",
        )


# ---------------------------------------------------------
# GET ROLE PERMISSIONS
# ---------------------------------------------------------

@router.get(
    "/{role_id}/permissions",
    response_model=RolePermissionResponse,
)
def get_role_permissions(
    role_id: int,
    current_user: User = Depends(require_permission("roles.view")),
    db: Session = Depends(get_db),
):
    role = _get_role_or_404(db, role_id)

    statement = (
        select(Permission)
        .join(
            RolePermission,
            RolePermission.permission_id == Permission.id,
        )
        .where(RolePermission.role_id == role.id)
        .order_by(Permission.id)
    )

    permissions = db.execute(statement).scalars().all()

    return {
        "role_id": role.id,
        "role_name": role.name,
        "permissions": permissions,
    }


# ---------------------------------------------------------
# ASSIGN / REVOKE ROLE PERMISSIONS
# ---------------------------------------------------------

@router.put(
    "/{role_id}/permissions",
    response_model=RolePermissionResponse,
)
def update_role_permissions(
    role_id: int,
    request: RolePermissionUpdate,
    http_request: Request,
    current_user: User = Depends(require_permission("roles.manage")),
    db: Session = Depends(get_db),
):
    _require_super_admin(db, current_user)

    role = _get_role_or_404(db, role_id)

    _protect_super_admin(role)

    permission_ids = request.permission_ids

    if permission_ids:
        permission_statement = (
            select(Permission)
            .where(Permission.id.in_(permission_ids))
        )

        permissions = (
            db.execute(permission_statement)
            .scalars()
            .all()
        )

        if len(permissions) != len(permission_ids):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="One or more permission IDs are invalid",
            )
    else:
        permissions = []

    existing_statement = (
        select(RolePermission)
        .where(RolePermission.role_id == role.id)
    )

    existing_rows = (
        db.execute(existing_statement)
        .scalars()
        .all()
    )

    old_permission_codes = _get_role_permission_codes(
        db,
        role.id,
    )

    new_permission_codes = sorted(
        permission.code for permission in permissions
    )

    if old_permission_codes == new_permission_codes:
        return {
            "role_id": role.id,
            "role_name": role.name,
            "permissions": permissions,
        }

    try:
        for row in existing_rows:
            db.delete(row)

        for permission in permissions:
            db.add(
                RolePermission(
                    role_id=role.id,
                    permission_id=permission.id,
                )
            )

        db.flush()

        _audit_role_change(
            db=db,
            current_user=current_user,
            http_request=http_request,
            action="UPDATE_ROLE_PERMISSIONS",
            role=role,
            description=f"Updated permissions for role: {role.name}",
            before_data={
                "permission_codes": old_permission_codes,
            },
            after_data={
                "permission_codes": new_permission_codes,
            },
            severity="WARNING",
        )

        db.commit()

        return {
            "role_id": role.id,
            "role_name": role.name,
            "permissions": permissions,
        }

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Unable to update role permissions",
        )
