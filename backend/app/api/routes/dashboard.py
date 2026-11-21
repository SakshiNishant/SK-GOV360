
from fastapi import APIRouter, Depends

from app.core.permissions import require_permission
from app.models import User


router = APIRouter(
    prefix="/api/v1/dashboard",
    tags=["Dashboard"],
)


@router.get("/me")
def dashboard_profile(
    current_user: User = Depends(
        require_permission("dashboard.view")
    ),
):
    return {
        "system": "SK-GOV360",
        "message": "Authentication and permission verified",
        "user": {
            "id": str(current_user.id),
            "full_name": current_user.full_name,
            "username": current_user.username,
            "is_super_admin": current_user.is_super_admin,
        },
    }
