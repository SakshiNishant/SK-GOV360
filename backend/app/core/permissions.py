
from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.core.permission_policy import SENSITIVE_PERMISSION_CODES
from app.db.session import get_db
from app.models import User
from app.services.permissions import (
    user_has_permission,
    user_is_super_admin,
)


def require_permission(permission_code: str):

    def permission_checker(
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:

        is_super_admin = user_is_super_admin(db, current_user.id)

        if (
            is_super_admin
            and permission_code not in SENSITIVE_PERMISSION_CODES
        ):
            return current_user

        if user_has_permission(
            db,
            current_user.id,
            permission_code,
        ):
            return current_user

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to perform this action.",
        )

    return permission_checker
