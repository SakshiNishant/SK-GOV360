"""Shared audit event contract and fail-closed adapter to the existing writer."""

from enum import StrEnum
import re
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session


class AuditOutcome(StrEnum):
    SUCCESS = "SUCCESS"
    FAILURE = "FAILURE"
    BLOCKED = "BLOCKED"


class AuditSeverity(StrEnum):
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"


_SENSITIVE_KEYS = frozenset({
    "password", "secret", "credential", "authorization", "citizen_name",
    "citizen_mobile", "citizen_email", "contact", "phone", "email",
    "narrative", "prompt", "document_text", "content", "access_token",
    "refresh_token", "encryption_key",
    "api_key", "private_key", "key_material", "token",
})


def _validate_metadata_keys(value, *, path=""):
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = re.sub(r"[^a-z0-9]", "", str(key).casefold())
            if normalized in _SENSITIVE_KEYS or any(
                fragment in normalized
                for fragment in ("password", "secret", "credential", "authorization",
                                 "citizenname", "citizenmobile", "citizenemail", "contact",
                                 "phone", "narrative", "prompt", "documenttext", "content",
                                 "accesstoken", "refreshtoken", "encryptionkey",
                                 "apikey", "privatekey", "keymaterial")
            ):
                raise ValueError(f"Sensitive audit metadata key is forbidden: {path}{key}")
            _validate_metadata_keys(child, path=f"{path}{key}.")
    elif isinstance(value, (list, tuple)):
        for child in value:
            _validate_metadata_keys(child, path=path)
    elif isinstance(value, str) and len(value) > 1000:
        raise ValueError("Audit metadata string exceeds the safe limit")


class AuditEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    actor_id: UUID | None = None
    action: str = Field(min_length=2, max_length=120)
    module: str = Field(min_length=2, max_length=80)
    outcome: AuditOutcome = AuditOutcome.SUCCESS
    severity: AuditSeverity = AuditSeverity.INFO
    record_id: str | None = Field(default=None, max_length=160)
    target_type: str | None = Field(default=None, max_length=80)
    target_id: str | None = Field(default=None, max_length=160)
    request_id: str | None = Field(default=None, max_length=100)
    ip_address: str | None = Field(default=None, max_length=64)
    user_agent: str | None = Field(default=None, max_length=500)
    event_category: str = Field(default="GENERAL", min_length=2, max_length=80)
    description: str | None = Field(default=None, max_length=300)
    before_data: dict | None = Field(default=None, max_length=40)
    after_data: dict | None = Field(default=None, max_length=40)
    metadata: dict = Field(default_factory=dict, max_length=40)

    @field_validator("metadata")
    @classmethod
    def reject_sensitive_metadata(cls, value):
        _validate_metadata_keys(value)
        return value

    @field_validator("before_data", "after_data")
    @classmethod
    def reject_sensitive_snapshots(cls, value):
        if value is not None:
            _validate_metadata_keys(value)
        return value


def write_audit_event(db: Session, event: AuditEvent):
    """Use the existing transactional/hash-chain writer; failures propagate."""
    from app.services.audit import create_audit_log

    return create_audit_log(
        db=db,
        user_id=event.actor_id,
        action=event.action,
        module=event.module,
        record_id=event.record_id,
        description=event.description,
        request_id=event.request_id,
        ip_address=event.ip_address,
        user_agent=event.user_agent,
        event_category=event.event_category,
        severity=event.severity.value,
        outcome=event.outcome.value,
        target_type=event.target_type,
        target_id=event.target_id,
        before_data=event.before_data,
        after_data=event.after_data,
        event_metadata=event.metadata,
    )
