import hashlib

from sqlalchemy import select

from app.models import AuditLog
from app.services.audit import _canonical_json


def verify_audit_hash(audit_log):
    payload = {
        "hash_version": audit_log.hash_version,
        "id": audit_log.id,
        "user_id": (
            str(audit_log.user_id)
            if audit_log.user_id
            else None
        ),
        "action": audit_log.action,
        "module": audit_log.module,
        "record_id": audit_log.record_id,
        "description": audit_log.description,
        "ip_address": audit_log.ip_address,
        "request_id": audit_log.request_id,
        "user_agent": audit_log.user_agent,
        "actor_roles": audit_log.actor_roles,
        "event_category": audit_log.event_category,
        "severity": audit_log.severity,
        "outcome": audit_log.outcome,
        "target_type": audit_log.target_type,
        "target_id": audit_log.target_id,
        "before_data": audit_log.before_data,
        "after_data": audit_log.after_data,
        "event_metadata": audit_log.event_metadata,
        "created_at": audit_log.created_at,
        "previous_hash": audit_log.previous_hash,
    }

    canonical_payload = _canonical_json(payload)

    hash_input = (
        (audit_log.previous_hash or "SK-GOV360-AUDIT-GENESIS-V1")
        + "|"
        + canonical_payload
    )

    expected_hash = hashlib.sha256(
        hash_input.encode("utf-8")
    ).hexdigest()

    assert audit_log.hash_version == 1
    assert len(audit_log.event_hash) == 64
    assert audit_log.event_hash == expected_hash


def test_ai_disabled_request_creates_valid_audit_record(
    postgres_client,
    postgres_context,
):
    db = postgres_context["db"]

    response = postgres_client.post(
        "/api/v1/ai/assistant",
        json={
            "prompt": "नागरिकांच्या तक्रारींचा गोपनीय सारांश",
            "language": "mr",
        },
    )

    assert response.status_code == 503

    request_id = response.headers.get("X-Request-ID")
    assert request_id

    audit_log = db.execute(
        select(AuditLog).where(
            AuditLog.request_id == request_id,
            AuditLog.action == "AI_ASSISTANT_REQUEST",
            AuditLog.module == "AI",
        )
    ).scalar_one_or_none()

    assert audit_log is not None

    assert audit_log.user_id == postgres_context["admin_user"].id
    assert audit_log.actor_roles == ["Super Admin"]
    assert audit_log.event_category == "AI"
    assert audit_log.outcome == "BLOCKED"
    assert audit_log.severity == "WARNING"

    assert audit_log.event_metadata == {
        "language": "mr",
        "reason": "AI_ENGINE_DISABLED",
    }

    # Sensitive prompt content must never be stored in audit.
    assert "prompt" not in (audit_log.event_metadata or {})
    assert "content" not in (audit_log.event_metadata or {})
    assert "गोपनीय सारांश" not in (audit_log.description or "")

    verify_audit_hash(audit_log)
