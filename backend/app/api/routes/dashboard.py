
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.permissions import require_permission
from app.db.session import get_db
from app.models import User
from app.services.permissions import user_is_super_admin


router = APIRouter(
    prefix="/api/v1/dashboard",
    tags=["Dashboard"],
)


@router.get("/me")
def dashboard_profile(
    current_user: User = Depends(
        require_permission("dashboard.view")
    ),
    db: Session = Depends(get_db),
):
    return {
        "system": "SK-GOV360",
        "message": "Authentication and permission verified",
        "user": {
            "id": str(current_user.id),
            "full_name": current_user.full_name,
            "username": current_user.username,
            "is_super_admin": user_is_super_admin(db, current_user.id),
        },
    }
