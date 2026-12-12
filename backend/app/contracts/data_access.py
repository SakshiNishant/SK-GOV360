"""Fail-closed source-data boundary for provider-backed AI and RAG workflows."""

from enum import StrEnum
from typing import Iterable

from fastapi import HTTPException

from app.core.access_scope import (
    GeographyLevel,
    GeographyScope,
    OrganizationLevel,
    OrganizationScope,
    ScopeGrant,
    ScopeRequirement,
    scope_matches,
)


class SourceDataClassification(StrEnum):
    PUBLIC = "public"
    INTERNAL = "internal"
    CONFIDENTIAL = "confidential"
    RESTRICTED_PERSONAL = "restricted_personal"
    GRIEVANCE_CONTACT = "grievance_contact"
    GRIEVANCE_CONTENT = "grievance_content"
    RESTRICTED_POLITICAL_ANALYSIS = "restricted_political_analysis"
    SYSTEM_CREDENTIALS = "system_credentials"
    UNCLASSIFIED = "unclassified"


# No source-data tier is currently approved for external AI processing.
AI_SOURCE_ALLOWED_CLASSIFICATIONS: frozenset[SourceDataClassification] = frozenset()


def ai_source_access_is_allowed(
    *,
    classification: SourceDataClassification,
    ai_permission_granted: bool,
    source_permission_granted: bool,
    requirement: ScopeRequirement,
    grants: Iterable[ScopeGrant] | None,
    approved_classifications: frozenset[SourceDataClassification] = AI_SOURCE_ALLOWED_CLASSIFICATIONS,
) -> bool:
    """Require both existing permission decisions, public data, and exact scope."""
    if not ai_permission_granted or not source_permission_granted:
        return False
    if classification not in approved_classifications:
        return False
    return scope_matches(requirement, grants)


def require_ai_source_access(**kwargs) -> None:
    if not ai_source_access_is_allowed(**kwargs):
        raise HTTPException(status_code=403, detail="AI access to this source is not permitted")


def document_source_classification(document) -> SourceDataClassification:
    """Missing or invalid source labels stay unclassified and cannot reach AI."""
    try:
        value = (document.document_metadata or {}).get("data_classification", "unclassified")
        return SourceDataClassification(value)
    except (AttributeError, TypeError, ValueError):
        return SourceDataClassification.UNCLASSIFIED


def document_scope_requirement(document) -> ScopeRequirement | None:
    """Read the exact persisted document scope; absent/malformed metadata denies."""
    try:
        access_scope = (document.document_metadata or {}).get("access_scope")
        if not isinstance(access_scope, dict):
            return None
        geo_data = access_scope.get("geography")
        org_data = access_scope.get("organization")
        geography = (
            GeographyScope(GeographyLevel(geo_data["level"]), geo_data["identifier"])
            if geo_data is not None else None
        )
        organization = (
            OrganizationScope(OrganizationLevel(org_data["level"]), org_data["identifier"])
            if org_data is not None else None
        )
        if geography is None and organization is None:
            return None
        return ScopeRequirement(
            geography=geography,
            organization=organization,
            record_id=str(document.id) if document.id is not None else None,
        )
    except (AttributeError, KeyError, TypeError, ValueError):
        return None
