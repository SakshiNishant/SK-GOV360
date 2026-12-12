"""Fail-closed geographic and organizational scope evaluation.

Evaluation remains database-independent. Persistent assignments are resolved
by the repository implementing ScopeGrantResolver. No route should infer a
grant or apply parent/child inheritance.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Iterable, Protocol
from uuid import UUID


class GeographyLevel(str, Enum):
    CONSTITUENCY = "constituency"
    DISTRICT = "district"
    STATE = "state"


class OrganizationLevel(str, Enum):
    DEPARTMENT = "department"
    OFFICE = "office"


class DataClassification(str, Enum):
    GENERAL_OPERATIONAL = "general_operational"
    GRIEVANCE_CASE = "grievance_case"
    GRIEVANCE_CONTACT = "grievance_contact"
    GRIEVANCE_NARRATIVE = "grievance_narrative"
    RESTRICTED_POLITICAL_ANALYSIS = "restricted_political_analysis"
    SYSTEM_CREDENTIALS = "system_credentials"


CLASSIFICATION_PERMISSION_CODES = {
    DataClassification.GENERAL_OPERATIONAL: None,
    DataClassification.GRIEVANCE_CASE: "grievances.view",
    DataClassification.GRIEVANCE_CONTACT: "grievances.contact.view",
    DataClassification.GRIEVANCE_NARRATIVE: "grievances.content.view",
    # No approved production permission mapping exists for these classes.
    DataClassification.RESTRICTED_POLITICAL_ANALYSIS: None,
    DataClassification.SYSTEM_CREDENTIALS: None,
}


@dataclass(frozen=True)
class GeographyScope:
    level: GeographyLevel
    identifier: str

    def __post_init__(self):
        normalized = self.identifier.strip().casefold()
        if not normalized:
            raise ValueError("Geographic scope identifier must not be blank")
        object.__setattr__(self, "identifier", normalized)


@dataclass(frozen=True)
class OrganizationScope:
    level: OrganizationLevel
    identifier: str

    def __post_init__(self):
        normalized = self.identifier.strip().casefold()
        if not normalized:
            raise ValueError("Organization scope identifier must not be blank")
        object.__setattr__(self, "identifier", normalized)


@dataclass(frozen=True)
class ScopeRequirement:
    """Exact resource scope; no parent/child scope inheritance is implied."""

    geography: GeographyScope | None = None
    organization: OrganizationScope | None = None
    record_id: str | None = None
    scope_required: bool = True
    record_assignment_required: bool = False


@dataclass(frozen=True)
class ScopeGrant:
    """One explicitly assigned scope tuple, optionally narrowed to records."""

    geography: GeographyScope | None = None
    organization: OrganizationScope | None = None
    record_ids: frozenset[str] = field(default_factory=frozenset)


class ScopeGrantResolver(Protocol):
    """Resolve effective grants; return None if the source is unavailable."""

    def resolve(self, user_id: UUID) -> Iterable[ScopeGrant] | None:
        """Return explicit grants only; implementations must not invent defaults."""

    def is_record_assigned(
        self,
        user_id: UUID,
        resource_type: str,
        record_id: UUID,
    ) -> bool | None:
        """Return None when this resolver cannot verify the assignment source."""


class EmptyScopeGrantResolver:
    """Safe placeholder for callers without a configured persistent resolver."""

    def resolve(self, user_id: UUID) -> tuple[ScopeGrant, ...]:
        return ()

    def is_record_assigned(
        self,
        user_id: UUID,
        resource_type: str,
        record_id: UUID,
    ) -> bool | None:
        return None


def access_is_allowed_for_user(
    *,
    user_id: UUID,
    resolver: ScopeGrantResolver,
    rbac_permission_granted: bool,
    classification: DataClassification,
    classification_permissions: frozenset[str],
    requirement: ScopeRequirement,
    resource_type: str | None = None,
) -> bool:
    """Resolve persisted grants and evaluate them; resolver failure denies."""
    try:
        grants = resolver.resolve(user_id)
    except Exception:
        return False
    if grants is None:
        return False

    if requirement.record_assignment_required:
        if not requirement.record_id or not resource_type:
            return False
        try:
            record_id = UUID(requirement.record_id)
            record_assigned = resolver.is_record_assigned(
                user_id,
                resource_type,
                record_id,
            )
        except (AttributeError, TypeError, ValueError):
            return False
        except Exception:
            return False
        if record_assigned is not True:
            return False

        grants = tuple(
            ScopeGrant(
                geography=grant.geography,
                organization=grant.organization,
                record_ids=grant.record_ids | frozenset({requirement.record_id}),
            )
            for grant in grants
            if grant.geography == requirement.geography
            and grant.organization == requirement.organization
            and (not grant.record_ids or requirement.record_id in grant.record_ids)
        )
    return access_is_allowed(
        rbac_permission_granted=rbac_permission_granted,
        classification=classification,
        classification_permissions=classification_permissions,
        requirement=requirement,
        grants=grants,
    )


def scope_matches(
    requirement: ScopeRequirement,
    grants: Iterable[ScopeGrant] | None,
) -> bool:
    """Return whether one explicit grant covers the exact required tuple."""
    if grants is None:
        return not requirement.scope_required and not requirement.record_assignment_required

    if requirement.record_assignment_required and not requirement.record_id:
        return False

    if requirement.scope_required and not (
        requirement.geography or requirement.organization
    ):
        return False

    if not requirement.scope_required:
        if not requirement.record_assignment_required:
            return True
        return _record_assignment_matches(requirement, grants)

    for grant in grants:
        # Exact tuple comparison prevents implicit geography, department, or
        # office inheritance and prevents combining unrelated grant rows.
        if grant.geography != requirement.geography:
            continue
        if grant.organization != requirement.organization:
            continue
        if _grant_record_matches(requirement, grant):
            return True

    return False


def _grant_record_matches(
    requirement: ScopeRequirement,
    grant: ScopeGrant,
) -> bool:
    if requirement.record_assignment_required:
        return requirement.record_id in grant.record_ids
    if grant.record_ids:
        return requirement.record_id is not None and requirement.record_id in grant.record_ids
    return True


def _record_assignment_matches(
    requirement: ScopeRequirement,
    grants: Iterable[ScopeGrant],
) -> bool:
    if not requirement.record_assignment_required:
        return True
    return any(
        requirement.record_id in grant.record_ids
        for grant in grants
    )


def access_is_allowed(
    *,
    rbac_permission_granted: bool,
    classification: DataClassification,
    classification_permissions: frozenset[str],
    requirement: ScopeRequirement,
    grants: Iterable[ScopeGrant] | None,
) -> bool:
    """Intersect RBAC, classification permission, scope, and record access.

    `rbac_permission_granted` must come from the centralized authorization
    service. Super Admin bypass policy is intentionally not reimplemented here.
    Sensitive classes with no approved permission mapping are denied.
    """
    if not rbac_permission_granted:
        return False

    classification_permission = CLASSIFICATION_PERMISSION_CODES.get(classification)
    if classification not in CLASSIFICATION_PERMISSION_CODES:
        return False
    if classification is not DataClassification.GENERAL_OPERATIONAL:
        if classification_permission is None:
            return False
        if classification_permission not in classification_permissions:
            return False

    return scope_matches(requirement, grants)
