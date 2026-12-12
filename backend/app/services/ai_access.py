"""Application-layer access gate for AI requests grounded in platform data."""

from ai_engine.core.contracts import AIRequest, AIResponse
from ai_engine.services.assistant import AIAssistantService

from app.contracts.data_access import (
    SourceDataClassification,
    document_source_classification,
    document_scope_requirement,
    require_ai_source_access,
)
from app.core.access_scope import ScopeGrant, ScopeRequirement


async def generate_from_authorized_source(
    assistant: AIAssistantService,
    request: AIRequest,
    *,
    classification: SourceDataClassification,
    ai_permission_granted: bool,
    source_permission_granted: bool,
    requirement: ScopeRequirement,
    grants: tuple[ScopeGrant, ...],
) -> AIResponse:
    """Gate source-grounded generation before invoking the existing provider layer."""
    require_ai_source_access(
        classification=classification,
        ai_permission_granted=ai_permission_granted,
        source_permission_granted=source_permission_granted,
        requirement=requirement,
        grants=grants,
    )
    return await assistant.generate(request)


async def generate_from_authorized_document(
    assistant: AIAssistantService,
    request: AIRequest,
    document,
    *,
    ai_permission_granted: bool,
    source_permission_granted: bool,
    grants: tuple[ScopeGrant, ...],
) -> AIResponse:
    """Bind classification and exact scope checks to the source document record."""
    requirement = document_scope_requirement(document)
    if requirement is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="AI access to this source is not permitted")
    return await generate_from_authorized_source(
        assistant,
        request,
        classification=document_source_classification(document),
        ai_permission_granted=ai_permission_granted,
        source_permission_granted=source_permission_granted,
        requirement=requirement,
        grants=grants,
    )
