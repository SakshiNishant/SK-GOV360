
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models import User, TokenRevocation


bearer_scheme = HTTPBearer()


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:

    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication token",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        token = credentials.credentials
        payload = decode_access_token(token)

        user_id = UUID(payload["sub"])
        jti = payload["jti"]

    except (jwt.InvalidTokenError, ValueError, KeyError, TypeError):
        raise credentials_error

    revoked_token = db.execute(
        select(TokenRevocation.id)
        .where(TokenRevocation.jti == jti)
        .limit(1)
    ).scalar_one_or_none()

    if revoked_token is not None:
        raise credentials_error

    user = db.execute(
        select(User).where(User.id == user_id)
    ).scalar_one_or_none()

    if user is None or not user.is_active:
        raise credentials_error

    return user
