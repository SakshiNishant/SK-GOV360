from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.contracts.api import APIErrorResponse, PageMetadata, ServiceError, ServiceErrorCode
from app.contracts.audit import AuditEvent, write_audit_event
from app.contracts.data_access import (
    SourceDataClassification,
    ai_source_access_is_allowed,
    require_ai_source_access,
)
from app.contracts.events import DomainEvent, NotificationIntent
from app.core.access_scope import GeographyLevel, GeographyScope, ScopeGrant, ScopeRequirement
from app.services import audit as audit_service
from app.services.ai_access import generate_from_authorized_document
from ai_engine.core.contracts import AIRequest, AIResponse


def run_immediate(coroutine):
    """Drive a fake, non-yielding async adapter without a Windows event loop."""
    try:
        coroutine.send(None)
    except StopIteration as completed:
        return completed.value
    raise AssertionError("Fake assistant unexpectedly yielded control")


def test_api_contract_preserves_existing_error_envelope_and_pagination():
    assert APIErrorResponse(detail="Access denied").model_dump() == {"detail": "Access denied"}
    assert APIErrorResponse(detail=[{"type": "missing", "loc": ["body", "name"]}]).detail
    assert PageMetadata(offset=0, limit=50).model_dump() == {"offset": 0, "limit": 50}


def test_ai_source_boundary_intersects_permissions_classification_and_exact_scope():
    geography = GeographyScope(GeographyLevel.CONSTITUENCY, str(uuid4()))
    requirement = ScopeRequirement(geography=geography)
    matching = ScopeGrant(geography=geography)
    other = ScopeGrant(geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(uuid4())))

    assert ai_source_access_is_allowed(
        classification=SourceDataClassification.PUBLIC,
        ai_permission_granted=True,
        source_permission_granted=True,
        requirement=requirement,
        grants=[matching],
        approved_classifications=frozenset({SourceDataClassification.PUBLIC}),
    )
    assert not ai_source_access_is_allowed(
        classification=SourceDataClassification.PUBLIC,
        ai_permission_granted=True,
        source_permission_granted=False,
        requirement=requirement,
        grants=[matching],
        approved_classifications=frozenset({SourceDataClassification.PUBLIC}),
    )
    assert not ai_source_access_is_allowed(
        classification=SourceDataClassification.GRIEVANCE_CONTENT,
        ai_permission_granted=True,
        source_permission_granted=True,
        requirement=requirement,
        grants=[matching],
    )
    assert not ai_source_access_is_allowed(
        classification=SourceDataClassification.PUBLIC,
        ai_permission_granted=True,
        source_permission_granted=True,
        requirement=requirement,
        grants=[other],
    )
    with pytest.raises(HTTPException):
        require_ai_source_access(
            classification=SourceDataClassification.RESTRICTED_POLITICAL_ANALYSIS,
            ai_permission_granted=True,
            source_permission_granted=True,
            requirement=requirement,
            grants=[matching],
        )


def test_event_and_notification_contracts_carry_references_not_message_content():
    event = DomainEvent(
        event_id=uuid4(),
        event_type="grievance.status_changed",
        occurred_at=datetime.now(timezone.utc),
        actor_id=uuid4(),
        correlation_id="req-123",
        aggregate_type="grievance",
        aggregate_id=uuid4(),
        attributes={"status": "resolved"},
    )
    assert event.schema_version == 1
    with pytest.raises(ValidationError):
        DomainEvent(
            **{
                **event.model_dump(),
                "attributes": {"citizen_mobile": "+911234567890"},
            }
        )

    intent = NotificationIntent(
        idempotency_key="grievance-abc-status-1",
        recipient_user_id=uuid4(),
        channel="in_app",
        template_key="grievance.status_changed",
        locale="mr",
        related_resource_type="grievance",
        related_resource_id=uuid4(),
        correlation_id="req-123",
    )
    assert "message" not in intent.model_dump()
    with pytest.raises(ValidationError):
        NotificationIntent(
            **{**intent.model_dump(), "message": "citizen complaint text"}
        )


def test_shared_audit_contract_rejects_sensitive_metadata_before_database_use():
    class DBMustNotBeTouched:
        def flush(self):
            pytest.fail("database must not be touched for invalid audit event")

    with pytest.raises(ValidationError):
        audit_service.create_audit_log(
            db=DBMustNotBeTouched(),
            user_id=uuid4(),
            action="DOCUMENT_VIEW",
            module="DOCUMENTS",
            event_metadata={"citizen_mobile": "+911234567890"},
        )
    with pytest.raises(ValidationError):
        audit_service.create_audit_log(
            db=DBMustNotBeTouched(),
            user_id=uuid4(),
            action="AI_REQUEST",
            module="AI",
            event_metadata={"access_token": "never-log-this"},
        )


def test_audit_event_writer_delegates_to_existing_hash_chain_writer(monkeypatch):
    captured = {}
    monkeypatch.setattr(audit_service, "create_audit_log", lambda **kwargs: captured.update(kwargs) or "written")
    event = AuditEvent(
        actor_id=uuid4(),
        action="DOCUMENT_VIEW",
        module="DOCUMENTS",
        target_type="DOCUMENT",
        target_id="doc-1",
        request_id="req-1",
        metadata={"version_number": 2},
    )

    result = write_audit_event(object(), event)

    assert result == "written"
    assert captured["event_metadata"] == {"version_number": 2}
    assert captured["target_id"] == "doc-1"


def test_document_ai_service_gates_unclassified_source_before_provider_call():
    class FakeAssistant:
        calls = 0

        async def generate(self, request):
            self.calls += 1
            return AIResponse(
                request_id=request.request_id,
                content="safe public response",
                language=request.language,
                provider="mock",
            )

    assistant = FakeAssistant()
    request = AIRequest(request_id="req-1", prompt="Summarize the public source")
    geography = GeographyScope(GeographyLevel.CONSTITUENCY, str(uuid4()))
    document = type("Document", (), {"document_metadata": {
        "data_classification": "public",
        "access_scope": {
            "geography": {"level": "constituency", "identifier": geography.identifier},
            "organization": None,
        },
    }, "id": uuid4()})()
    requirements = ScopeRequirement(geography=geography)
    grants = (ScopeGrant(geography=geography),)

    with pytest.raises(HTTPException):
        run_immediate(generate_from_authorized_document(
            assistant,
            request,
            document,
            ai_permission_granted=True,
            source_permission_granted=True,
            grants=grants,
        ))
    assert assistant.calls == 0

    document.document_metadata = {}
    with pytest.raises(HTTPException):
        run_immediate(generate_from_authorized_document(
            assistant,
            request,
            document,
            ai_permission_granted=True,
            source_permission_granted=True,
            grants=grants,
        ))
    assert assistant.calls == 0


def test_service_error_maps_to_existing_detail_envelope():
    error = ServiceError(ServiceErrorCode.UNAVAILABLE, "Service unavailable").to_http_exception()
    assert error.status_code == 503
    assert error.detail == "Service unavailable"
