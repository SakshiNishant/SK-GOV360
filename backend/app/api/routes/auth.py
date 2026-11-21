from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status, Request
from pydantic import BaseModel, Field
from sqlalchemy import select, or_
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import User
from app.core.security import verify_password, create_access_token
from app.services.audit import create_audit_log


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


@router.post("/login", response_model=LoginResponse)
def login(
    request: LoginRequest,
    http_request: Request,
    db: Session = Depends(get_db),
):
    statement = select(User).where(
        or_(
            User.username == request.identity,
            User.email == request.identity,
        )
    )

    user = db.execute(statement).scalar_one_or_none()

    if (
        user is None
        or not user.is_active
        or not verify_password(request.password, user.password_hash)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username/email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token(
        subject=str(user.id),
        expires_delta=timedelta(minutes=30),
    )


    create_audit_log(
        db=db,
        user_id=user.id,
        action="LOGIN",
        module="AUTH",
        description="User logged in successfully",
        ip_address=http_request.client.host if http_request.client else None,
        request_id=getattr(http_request.state, "request_id", None),
        user_agent=(http_request.headers.get("user-agent") or "")[:500] or None,
    )


    return LoginResponse(
        access_token=token,
        expires_in=1800,
    )
