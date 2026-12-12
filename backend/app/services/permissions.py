
from sqlalchemy import select, exists
from sqlalchemy.orm import Session

from app.core.permission_policy import super_admin_assignable_permission_codes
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


def get_user_role_names(
    db: Session,
    user_id,
) -> list[str]:
    """Return sorted role names assigned to the given user."""
    statement = (
        select(Role.name)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == user_id)
        .order_by(Role.name)
    )
    return list(db.execute(statement).scalars().all())


def get_user_effective_permissions(
    db: Session,
    user_id,
    *,
    is_super_admin: bool | None = None,
) -> list[str]:
    """Resolve effective permission codes without bypassing sensitive permissions."""
    explicit_stmt = (
        select(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(UserRole, UserRole.role_id == RolePermission.role_id)
        .where(UserRole.user_id == user_id)
    )
    effective = set(db.execute(explicit_stmt).scalars().all())

    super_admin = (
        user_is_super_admin(db, user_id)
        if is_super_admin is None
        else is_super_admin
    )
    if super_admin:
        all_codes = db.execute(select(Permission.code)).scalars().all()
        effective.update(super_admin_assignable_permission_codes(all_codes))

    return sorted(effective)
