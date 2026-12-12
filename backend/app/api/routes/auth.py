from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
    Request,
)
from fastapi.security import HTTPAuthorizationCredentials

from pydantic import BaseModel, Field
from sqlalchemy import select, or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.models import User, TokenRevocation
from app.core.security import (
    verify_password,
    create_access_token,
    decode_access_token,
)
from app.core.dependencies import (
    get_current_user,
    bearer_scheme,
)
from app.services.audit import create_audit_log
from app.services.login_rate_limit import (
    get_active_login_block,
    record_failed_login,
    clear_identity_login_failures,
)
from app.services.permissions import (
    get_user_effective_permissions,
    get_user_role_names,
    user_is_super_admin,
)


router = APIRouter(
    prefix="/api/v1/auth",
    tags=["Authentication"],
)


class LoginRequest(BaseModel):
    identity: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class AuthUserSummary(BaseModel):
    id: UUID
    full_name: str
    username: str
    email: str | None = None
    mobile: str | None = None
    is_active: bool
    is_super_admin: bool


class AuthMeResponse(BaseModel):
    system: str = "SK-GOV360"
    user: AuthUserSummary
    roles: list[str]
    permissions: list[str]
    scope_assignments_enabled: bool


@router.post("/login", response_model=LoginResponse)
def login(
    request: LoginRequest,
    http_request: Request,
    db: Session = Depends(get_db),
):
    ip_address = (
        http_request.client.host
        if http_request.client
        else None
    )

    request_id = getattr(
        http_request.state,
        "request_id",
        None,
    )

    user_agent = (
        http_request.headers.get("user-agent") or ""
    )[:500] or None

    # STEP 1: Check existing rate-limit blocks.
    active_block = get_active_login_block(
        db=db,
        ip_address=ip_address,
        identity=request.identity,
    )

    if active_block["blocked"]:
        create_audit_log(
            db=db,
            user_id=None,
            action="LOGIN_RATE_LIMITED",
            module="AUTH",
            description="Login temporarily blocked by rate limit",
            ip_address=ip_address,
            request_id=request_id,
            user_agent=user_agent,
            event_category="AUTHENTICATION",
            severity="WARNING",
            outcome="BLOCKED",
            event_metadata={
                "scope": active_block["scope"],
                "retry_after": active_block["retry_after"],
            },
        )

        db.commit()

        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts. Try again later.",
            headers={
                "Retry-After": str(active_block["retry_after"])
            },
        )

    # STEP 2: Verify credentials.
    statement = select(User).where(
        or_(
            User.username == request.identity,
            User.email == request.identity,
        )
    )

    user = db.execute(statement).scalar_one_or_none()

    valid_login = (
        user is not None
        and user.is_active
        and verify_password(
            request.password,
            user.password_hash,
        )
    )

    # STEP 3: Handle failed login.
    if not valid_login:
        rate_result = record_failed_login(
            db=db,
            ip_address=ip_address,
            identity=request.identity,
        )

        create_audit_log(
            db=db,
            user_id=user.id if user is not None else None,
            action="LOGIN_FAILED",
            module="AUTH",
            description="Failed login attempt",
            ip_address=ip_address,
            request_id=request_id,
            user_agent=user_agent,
            event_category="AUTHENTICATION",
            severity="WARNING",
            outcome="FAILURE",
            target_type="USER" if user is not None else None,
            target_id=str(user.id) if user is not None else None,
        )

        if rate_result["blocked"]:
            create_audit_log(
                db=db,
                user_id=user.id if user is not None else None,
                action="LOGIN_RATE_LIMITED",
                module="AUTH",
                description="Login temporarily blocked after failed attempts",
                ip_address=ip_address,
                request_id=request_id,
                user_agent=user_agent,
                event_category="AUTHENTICATION",
                severity="WARNING",
                outcome="BLOCKED",
                event_metadata={
                    "scope": rate_result["scope"],
                    "retry_after": rate_result["retry_after"],
                },
            )

        # Commit counter and audit events together.
        db.commit()

        if rate_result["blocked"]:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many login attempts. Try again later.",
                headers={
                    "Retry-After": str(rate_result["retry_after"])
                },
            )

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username/email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # STEP 4: Successful login - clear only IP + identity bucket.
    clear_identity_login_failures(
        db=db,
        ip_address=ip_address,
        identity=request.identity,
    )

    # STEP 5: Generate access token.
    token = create_access_token(
        subject=str(user.id),
        expires_delta=timedelta(minutes=30),
    )

    # STEP 6: Record successful login.
    create_audit_log(
        db=db,
        user_id=user.id,
        action="LOGIN",
        module="AUTH",
        description="User logged in successfully",
        ip_address=ip_address,
        request_id=request_id,
        user_agent=user_agent,
        event_category="AUTHENTICATION",
        severity="INFO",
        outcome="SUCCESS",
        target_type="USER",
        target_id=str(user.id),
    )

    db.commit()

    return LoginResponse(
        access_token=token,
        expires_in=1800,
    )


@router.post("/logout")
def logout(
    http_request: Request,
    current_user: User = Depends(get_current_user),
    credentials: HTTPAuthorizationCredentials = Depends(
        bearer_scheme
    ),
    db: Session = Depends(get_db),
):
    payload = decode_access_token(credentials.credentials)

    jti = payload["jti"]

    expires_at = datetime.fromtimestamp(
        payload["exp"],
        tz=timezone.utc,
    )

    existing_revocation = db.execute(
        select(TokenRevocation.id)
        .where(TokenRevocation.jti == jti)
        .limit(1)
    ).scalar_one_or_none()

    if existing_revocation is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token already revoked",
        )

    db.add(
        TokenRevocation(
            jti=jti,
            user_id=current_user.id,
            expires_at=expires_at,
            reason="LOGOUT",
        )
    )

    create_audit_log(
        db=db,
        user_id=current_user.id,
        action="LOGOUT",
        module="AUTH",
        description="User logged out successfully",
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
        event_category="AUTHENTICATION",
        severity="INFO",
        outcome="SUCCESS",
        target_type="USER",
        target_id=str(current_user.id),
    )

    db.commit()

    return {
        "message": "Logout successful",
    }


@router.get("/me", response_model=AuthMeResponse)
def get_authenticated_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    is_super_admin = user_is_super_admin(db, current_user.id)
    roles = get_user_role_names(db, current_user.id)
    permissions = get_user_effective_permissions(
        db,
        current_user.id,
        is_super_admin=is_super_admin,
    )
    return AuthMeResponse(
        user=AuthUserSummary(
            id=current_user.id,
            full_name=current_user.full_name,
            username=current_user.username,
            email=getattr(current_user, "email", None),
            mobile=getattr(current_user, "mobile", None),
            is_active=bool(getattr(current_user, "is_active", True)),
            is_super_admin=is_super_admin,
        ),
        roles=roles,
        permissions=permissions,
        scope_assignments_enabled=settings.SCOPE_ASSIGNMENTS_ENABLED,
    )
