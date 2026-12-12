"""Safe, provider-neutral domain event and notification intent contracts."""

from datetime import datetime
from enum import StrEnum
import re
from typing import Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.contracts.audit import AuditEvent

_EVENT_ATTRIBUTE_KEYS = frozenset({
    "status", "priority", "outcome", "reference_code", "document_id",
    "document_version_id", "job_id", "grievance_id", "constituency_id",
    "area_id", "department_id", "office_id", "assignment_id", "due_at",
    "language", "channel", "version_number",
})


class NotificationChannel(StrEnum):
    IN_APP = "in_app"
    WHATSAPP = "whatsapp"
    EMAIL = "email"
    SMS = "sms"


class NotificationConsent(StrEnum):
    ALLOWED = "allowed"
    DENIED = "denied"
    UNKNOWN = "unknown"


class DomainEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    event_id: UUID
    event_type: str = Field(min_length=3, max_length=120, pattern=r"^[a-z][a-z0-9_.-]+$")
    schema_version: int = Field(default=1, ge=1)
    occurred_at: datetime
    actor_id: UUID | None = None
    correlation_id: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_.:-]+$")
    aggregate_type: str = Field(min_length=1, max_length=80)
    aggregate_id: UUID
    # Events carry identifiers and state labels, never document/citizen content.
    attributes: dict[str, str | int | float | bool | None] = Field(default_factory=dict, max_length=40)

    @field_validator("attributes")
    @classmethod
    def allow_only_reference_attributes(cls, value):
        if any(key not in _EVENT_ATTRIBUTE_KEYS for key in value):
            raise ValueError("Domain events may contain only approved reference attributes")
        if any(isinstance(item, str) and len(item) > 200 for item in value.values()):
            raise ValueError("Domain event attribute exceeds the safe limit")
        state_fields = {"status", "priority", "outcome", "language", "channel"}
        for key in state_fields.intersection(value):
            item = value[key]
            if isinstance(item, str) and not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", item):
                raise ValueError("Domain event state attributes must be machine values")
        return value


class NotificationIntent(BaseModel):
    """Delivery request metadata only; no message body or contact data is stored."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    idempotency_key: str = Field(
        min_length=8, max_length=160, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]+$"
    )
    recipient_user_id: UUID
    channel: NotificationChannel
    template_key: str = Field(min_length=3, max_length=120, pattern=r"^[a-z][a-z0-9_.-]+$")
    locale: str = Field(pattern=r"^(mr|hi|en)$")
    related_resource_type: str = Field(min_length=1, max_length=80)
    related_resource_id: UUID
    requested_by_id: UUID | None = None
    correlation_id: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_.:-]+$")


class DomainEventPublisher(Protocol):
    def publish(self, event: DomainEvent) -> None:
        """Persist or deliver one event according to the owning platform adapter."""


class NotificationIntentRepository(Protocol):
    def enqueue_once(self, intent: NotificationIntent, audit_event: AuditEvent) -> bool:
        """Persist intent and audit event atomically; false means duplicate key."""


class NotificationConsentProvider(Protocol):
    def get_consent(self, recipient_user_id: UUID, channel: NotificationChannel) -> NotificationConsent:
        """Return UNKNOWN when consent cannot be established; UNKNOWN must not send."""


class NotificationDeliveryAdapter(Protocol):
    def deliver(self, intent: NotificationIntent) -> str:
        """Deliver a server-rendered template without accepting arbitrary message text."""
