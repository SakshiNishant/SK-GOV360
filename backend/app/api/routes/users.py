from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.permissions import require_permission
from app.core.security import hash_password
from app.db.session import get_db
from app.models import User, Role, UserRole
from app.schemas.user import UserCreate, UserResponse, UserStatusUpdate
from app.services.audit import create_audit_log
from app.services.permissions import user_is_super_admin


router = APIRouter(prefix="/api/v1/users", tags=["User Management"])


@router.post("/", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    request: UserCreate,
    http_request: Request,
    current_user: User = Depends(require_permission("users.manage")),
    db: Session = Depends(get_db),
):
    # Only an existing Super Admin can create users.
    if not user_is_super_admin(db, current_user.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Super Admin can create users",
        )

    role = db.get(Role, request.role_id)

    if role is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Role not found",
        )

    # Super Admin cannot be assigned through normal user creation.
    if role.name == "Super Admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Super Admin role cannot be assigned through this API",
        )

    user = User(
        full_name=request.full_name.strip(),
        username=request.username.strip(),
        email=request.email.strip() if request.email else None,
        mobile=request.mobile.strip() if request.mobile else None,
        password_hash=hash_password(request.password),
        is_active=True,
        is_super_admin=False,
    )

    try:
        db.add(user)
        db.flush()

        db.add(
            UserRole(
                user_id=user.id,
                role_id=role.id,
            )
        )

        create_audit_log(
            db=db,
            user_id=current_user.id,
            action="CREATE_USER",
            module="USER_MANAGEMENT",
            record_id=str(user.id),
            description=f"Created user: {user.username}",
            ip_address=(
                http_request.client.host
                if http_request.client
                else None
            ),
            request_id=getattr(
                http_request.state,
                "request_id",
                None,
            ),
            user_agent=(
                http_request.headers.get("user-agent") or ""
            )[:500] or None,
            event_category="USER_MANAGEMENT",
            severity="INFO",
            outcome="SUCCESS",
            target_type="USER",
            target_id=str(user.id),
            after_data={
                "username": user.username,
                "role": role.name,
                "is_active": True,
                "is_super_admin": False,
            },
        )

        db.commit()
        db.refresh(user)

        return user

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username, email or mobile already exists",
        )


@router.get("/", response_model=list[UserResponse])
def list_users(
    current_user: User = Depends(require_permission("users.view")),
    db: Session = Depends(get_db),
):
    statement = (
        select(User)
        .order_by(User.created_at.desc())
        .limit(200)
    )

    return db.execute(statement).scalars().all()


@router.patch("/{user_id}/status", response_model=UserResponse)
def update_user_status(
    user_id: UUID,
    request: UserStatusUpdate,
    http_request: Request,
    current_user: User = Depends(require_permission("users.manage")),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    # Prevent self-deactivation.
    if user.id == current_user.id and not request.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot deactivate your own account",
        )

    # Protect Super Admin using both role and Boolean flag.
    if (
        user.is_super_admin
        or user_is_super_admin(db, user.id)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Super Admin account cannot be deactivated through this API",
        )

    old_status = user.is_active
    new_status = request.is_active

    if old_status != new_status:
        user.is_active = new_status

        action = (
            "ACTIVATE_USER"
            if new_status
            else "DEACTIVATE_USER"
        )

        create_audit_log(
            db=db,
            user_id=current_user.id,
            action=action,
            module="USER_MANAGEMENT",
            record_id=str(user.id),
            description=f"{action}: {user.username}",
            ip_address=(
                http_request.client.host
                if http_request.client
                else None
            ),
            request_id=getattr(
                http_request.state,
                "request_id",
                None,
            ),
            user_agent=(
                http_request.headers.get("user-agent") or ""
            )[:500] or None,
            event_category="USER_MANAGEMENT",
            severity=(
                "WARNING"
                if not new_status
                else "INFO"
            ),
            outcome="SUCCESS",
            target_type="USER",
            target_id=str(user.id),
            before_data={
                "is_active": old_status,
            },
            after_data={
                "is_active": new_status,
            },
        )

    db.commit()
    db.refresh(user)

    return user
