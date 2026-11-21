
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, Role, UserRole


def create_audit_log(
    db: Session,
    user_id,
    action: str,
    module: str,
    record_id: str | None = None,
    description: str | None = None,
    ip_address: str | None = None,
    request_id: str | None = None,
    user_agent: str | None = None,
):
    actor_roles = None

    if user_id is not None:
        role_statement = (
            select(Role.name)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == user_id)
            .order_by(Role.name)
        )

        actor_roles = list(db.execute(role_statement).scalars().all())

    audit_log = AuditLog(
        user_id=user_id,
        action=action,
        module=module,
        record_id=record_id,
        description=description,
        ip_address=ip_address,
        request_id=request_id,
        user_agent=user_agent,
        actor_roles=actor_roles,
    )

    db.add(audit_log)
    db.commit()
    db.refresh(audit_log)

    return audit_log
