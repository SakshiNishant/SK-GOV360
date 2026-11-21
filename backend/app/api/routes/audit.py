
from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from uuid import UUID
from app.core.permissions import require_permission
from app.db.session import get_db
from app.models import AuditLog, User


router = APIRouter(
    prefix="/api/v1/audit",
    tags=["Audit Logs"],
)


@router.get("/")
def list_audit_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    action: str | None = None,
    module: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    current_user: User = Depends(require_permission("audit.view")),
    db: Session = Depends(get_db),
    user_id: UUID | None = None,
):
    filters = []

    if action:
        filters.append(AuditLog.action == action.upper())

    if module:
        filters.append(AuditLog.module == module.upper())

    if user_id:
        filters.append(AuditLog.user_id == user_id)

    if date_from and date_to and date_from > date_to:
        raise HTTPException(
            status_code=400,
            detail="date_from cannot be greater than date_to",
        )

    if date_from:
        start_datetime = datetime.combine(
            date_from,
            time.min,
            tzinfo=timezone(timedelta(hours=5, minutes=30)),
        )
        filters.append(AuditLog.created_at >= start_datetime)

    if date_to:
        end_datetime = datetime.combine(
            date_to + timedelta(days=1),
            time.min,
            tzinfo=timezone(timedelta(hours=5, minutes=30)),
        )
        filters.append(AuditLog.created_at < end_datetime)

    count_statement = (
        select(func.count(AuditLog.id))
        .where(*filters)
    )

    total = db.execute(count_statement).scalar_one()

    statement = (
        select(
            AuditLog,
            User.username,
            User.full_name,
        )
        .outerjoin(User, AuditLog.user_id == User.id)
        .where(*filters)
        .order_by(
            AuditLog.created_at.desc(),
            AuditLog.id.desc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )

    results = db.execute(statement).all()

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size,
        "items": [
            {
                "id": log.id,
                "user_id": str(log.user_id),
                "username": username,
                "full_name": full_name,
                "action": log.action,
                "module": log.module,
                "record_id": log.record_id,
                "description": log.description,
                "ip_address": log.ip_address,
                "request_id": log.request_id,
                "user_agent": log.user_agent,
                "actor_roles": log.actor_roles,
                "created_at": log.created_at,
            }
            for log, username, full_name in results
        ],
    }
