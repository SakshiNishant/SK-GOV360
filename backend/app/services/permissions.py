
from sqlalchemy import select, exists
from sqlalchemy.orm import Session

from app.models import Role, UserRole, RolePermission, Permission


def user_has_permission(
    db: Session,
    user_id,
    permission_code: str,
) -> bool:

    statement = select(
        exists().where(
            UserRole.user_id == user_id,
            RolePermission.role_id == UserRole.role_id,
            RolePermission.permission_id == Permission.id,
            Permission.code == permission_code,
        )
    )

    return bool(db.execute(statement).scalar())


def user_is_super_admin(
    db: Session,
    user_id,
) -> bool:

    statement = (
        select(Role.id)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(
            UserRole.user_id == user_id,
            Role.name == "Super Admin",
        )
    )

    return db.execute(statement).first() is not None
