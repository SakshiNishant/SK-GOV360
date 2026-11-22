
import hashlib
import json
import sys
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import AuditLog


GENESIS_HASH = "SK-GOV360-AUDIT-GENESIS-V1"


def json_default(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()

    if isinstance(value, (UUID, Decimal)):
        return str(value)

    raise TypeError(
        f"Unsupported audit hash value: {type(value).__name__}"
    )


def canonical_json(payload):
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=json_default,
    )


def calculate_event_hash(event):
    payload = {
        "hash_version": event.hash_version,
        "id": event.id,
        "user_id": str(event.user_id) if event.user_id else None,
        "action": event.action,
        "module": event.module,
        "record_id": event.record_id,
        "description": event.description,
        "ip_address": event.ip_address,
        "request_id": event.request_id,
        "user_agent": event.user_agent,
        "actor_roles": event.actor_roles,
        "event_category": event.event_category,
        "severity": event.severity,
        "outcome": event.outcome,
        "target_type": event.target_type,
        "target_id": event.target_id,
        "before_data": event.before_data,
        "after_data": event.after_data,
        "event_metadata": event.event_metadata,
        "created_at": event.created_at,
        "previous_hash": event.previous_hash,
    }

    canonical_payload = canonical_json(payload)

    hash_input = (
        (event.previous_hash or GENESIS_HASH)
        + "|"
        + canonical_payload
    )

    return hashlib.sha256(
        hash_input.encode("utf-8")
    ).hexdigest()


def verify_audit_chain():
    db = SessionLocal()

    try:
        events = db.execute(
            select(AuditLog).order_by(AuditLog.id.asc())
        ).scalars().all()

        if not events:
            print("NO AUDIT RECORDS FOUND")
            return False

        errors = []
        previous_event_hash = None
        chain_started = False
        legacy_count = 0
        hashed_count = 0
        missing_hash_count = 0

        print("\nSK-GOV360 AUDIT INTEGRITY REPORT")
        print("=" * 48)

        for event in events:

            # Old records before the hash chain are legacy records.
            if not chain_started and event.event_hash is None:
                legacy_count += 1
                continue

            # First hashed record starts the chain.
            if event.event_hash is not None and not chain_started:
                chain_started = True

            # Detect missing hashes after chain initialization.
            if event.event_hash is None:
                missing_hash_count += 1
                errors.append(
                    f"ID {event.id}: Missing event hash after chain start"
                )
                continue

            hashed_count += 1

            # Validate supported hash version.
            if event.hash_version != 1:
                errors.append(
                    f"ID {event.id}: Unsupported hash version"
                )
                previous_event_hash = event.event_hash
                continue

            # Validate previous hash link.
            if event.previous_hash != previous_event_hash:
                errors.append(
                    f"ID {event.id}: Previous hash link mismatch"
                )

            # Recalculate and compare event hash.
            calculated_hash = calculate_event_hash(event)

            if calculated_hash != event.event_hash:
                errors.append(
                    f"ID {event.id}: Event hash mismatch"
                )

            previous_event_hash = event.event_hash

        print(f"Legacy records skipped: {legacy_count}")
        print(f"Hashed records checked: {hashed_count}")
        print(f"Missing hashes detected: {missing_hash_count}")

        if not chain_started:
            errors.append("Hash chain has not been initialized")

        if errors:
            print("\nINTEGRITY VERIFICATION FAILED")

            for error in errors:
                print("ERROR:", error)

            return False

        print("Hash calculation: PASSED")
        print("Hash chain links: PASSED")
        print("Missing hash detection: PASSED")
        print("Overall integrity: PASSED")

        return True

    except Exception as exc:
        print("VERIFICATION ERROR:", type(exc).__name__)
        print(str(exc))
        return False

    finally:
        db.close()


if __name__ == "__main__":
    success = verify_audit_chain()
    sys.exit(0 if success else 1)
