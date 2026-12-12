
import hashlib
import json
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select, func, text
from sqlalchemy.orm import Session

from app.contracts.audit import AuditEvent
from app.models import AuditLog, Role, UserRole


# Fixed PostgreSQL transaction-level advisory lock.
AUDIT_LOCK_KEY_1 = 720360
AUDIT_LOCK_KEY_2 = 1

HASH_VERSION = 1


def _json_default(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()

    if isinstance(value, (UUID, Decimal)):
        return str(value)

    raise TypeError(
        f"Unsupported audit hash value: {type(value).__name__}"
    )


def _canonical_json(payload: dict) -> str:
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=_json_default,
    )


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
    event_category: str = "GENERAL",
    severity: str = "INFO",
    outcome: str = "SUCCESS",
    target_type: str | None = None,
    target_id: str | None = None,
    before_data: dict | None = None,
    after_data: dict | None = None,
    event_metadata: dict | None = None,
):
    # Validate all audit callers against the shared privacy-safe contract before
    # touching the database. Any failure propagates so the caller can roll back.
    event = AuditEvent(
        actor_id=user_id,
        action=action,
        module=module,
        record_id=record_id,
        description=description,
        ip_address=ip_address,
        request_id=request_id,
        user_agent=(user_agent or "")[:500] or None,
        event_category=event_category,
        severity=severity,
        outcome=outcome,
        target_type=target_type,
        target_id=target_id,
        before_data=before_data,
        after_data=after_data,
        metadata=event_metadata or {},
    )
    user_agent = event.user_agent

    # Flush pending user and role changes first.
    db.flush()

    # Serialize audit writers in this transaction.
    db.execute(
        select(
            func.pg_advisory_xact_lock(
                AUDIT_LOCK_KEY_1,
                AUDIT_LOCK_KEY_2,
            )
        )
    )

    actor_roles = None

    if user_id is not None:
        role_statement = (
            select(Role.name)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == user_id)
            .order_by(Role.name)
        )

        actor_roles = list(
            db.execute(role_statement).scalars().all()
        )

    # Get the latest committed hash.
    previous_hash = db.execute(
        select(AuditLog.event_hash)
        .where(AuditLog.event_hash.is_not(None))
        .order_by(AuditLog.id.desc())
        .limit(1)
    ).scalar_one_or_none()

    # Reserve ID and database timestamp before INSERT.
    result = db.execute(
        text(
            "SELECT "
            "nextval('audit.audit_logs_id_seq'::regclass), "
            "clock_timestamp()"
        )
    ).one()

    event_id = result[0]
    created_at = result[1]

    hash_payload = {
        "hash_version": HASH_VERSION,
        "id": event_id,
        "user_id": str(user_id) if user_id else None,
        "action": action,
        "module": module,
        "record_id": record_id,
        "description": description,
        "ip_address": ip_address,
        "request_id": request_id,
        "user_agent": user_agent,
        "actor_roles": actor_roles,
        "event_category": event_category,
        "severity": severity,
        "outcome": outcome,
        "target_type": target_type,
        "target_id": target_id,
        "before_data": before_data,
        "after_data": after_data,
        "event_metadata": event_metadata,
        "created_at": created_at,
        "previous_hash": previous_hash,
    }

    canonical_payload = _canonical_json(hash_payload)

    hash_input = (
        (previous_hash or "SK-GOV360-AUDIT-GENESIS-V1")
        + "|"
        + canonical_payload
    )

    event_hash = hashlib.sha256(
        hash_input.encode("utf-8")
    ).hexdigest()

    # Insert the complete record with its hash.
    audit_log = AuditLog(
        id=event_id,
        user_id=user_id,
        action=action,
        module=module,
        record_id=record_id,
        description=description,
        ip_address=ip_address,
        request_id=request_id,
        user_agent=user_agent,
        actor_roles=actor_roles,
        event_category=event_category,
        severity=severity,
        outcome=outcome,
        target_type=target_type,
        target_id=target_id,
        before_data=before_data,
        after_data=after_data,
        event_metadata=event_metadata,
        previous_hash=previous_hash,
        event_hash=event_hash,
        hash_version=HASH_VERSION,
        created_at=created_at,
    )

    db.add(audit_log)
    db.flush()

    # Commit is controlled by the calling API route.
    return audit_log
