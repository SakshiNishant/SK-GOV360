"""Route helpers for fail-closed geographic and organizational authorization."""

from uuid import UUID

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.access_scope import (
    DataClassification,
    EmptyScopeGrantResolver,
    ScopeGrantResolver,
    ScopeRequirement,
    access_is_allowed_for_user,
)
from app.core.config import settings
from app.db.session import get_db
from app.repositories.access_scopes import AccessScopeRepository
from app.services.permissions import user_is_super_admin


def get_scope_resolver(request: Request, db: Session = Depends(get_db)) -> ScopeGrantResolver:
    """Allow test/deployment injection; persistent reads require explicit activation."""
    if not settings.SCOPE_ASSIGNMENTS_ENABLED:
        return _UnconfiguredScopeGrantResolver(db)
    injected = getattr(request.app.state, "scope_grant_resolver", None)
    if injected is not None:
        return injected
    return AccessScopeRepository(db)


class _UnconfiguredScopeGrantResolver(EmptyScopeGrantResolver):
    """Avoid the assignment table while retaining established role membership."""

    def __init__(self, db: Session):
        self.db = db

    def is_super_admin(self, user_id: UUID) -> bool:
        try:
            return user_is_super_admin(self.db, user_id)
        except Exception:
            return False


def require_scoped_access(
    *,
    user_id: UUID,
    resolver: ScopeGrantResolver,
    requirement: ScopeRequirement,
    classification: DataClassification = DataClassification.GENERAL_OPERATIONAL,
    classification_permissions: frozenset[str] = frozenset(),
    resource_type: str | None = None,
) -> None:
    """Raise generic HTTP errors; callers retain existing RBAC dependencies."""
    if (
        not requirement.record_assignment_required
        and has_scope_administration_bypass(user_id, resolver, classification)
    ):
        return
    grants = resolve_scope_grants(user_id, resolver)
    record_assigned = None
    if requirement.record_assignment_required:
        try:
            if not requirement.record_id or not resource_type:
                raise ValueError("record assignment context is incomplete")
            record_assigned = resolver.is_record_assigned(
                user_id, resource_type, UUID(requirement.record_id)
            )
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Access scope service unavailable") from exc
        if record_assigned is None:
            raise HTTPException(status_code=503, detail="Access scope service unavailable")
        if record_assigned is not True:
            raise HTTPException(status_code=403, detail="Access denied")
    allowed = access_is_allowed_for_user(
        user_id=user_id,
        resolver=_ResolvedGrantResolver(resolver, grants, record_assigned),
        rbac_permission_granted=True,
        classification=classification,
        classification_permissions=classification_permissions,
        requirement=requirement,
        resource_type=resource_type,
    )
    if not allowed:
        raise HTTPException(status_code=403, detail="Access denied")


def has_scope_administration_bypass(
    user_id: UUID,
    resolver: ScopeGrantResolver,
    classification: DataClassification = DataClassification.GENERAL_OPERATIONAL,
) -> bool:
    """Honor authoritative Super Admin membership except protected data classes."""
    if classification not in {
        DataClassification.GENERAL_OPERATIONAL,
        DataClassification.GRIEVANCE_CASE,
    }:
        return False
    membership_check = getattr(resolver, "is_super_admin", None)
    if membership_check is None:
        return False
    try:
        return membership_check(user_id) is True
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Access scope service unavailable") from exc


def resolve_scope_grants(user_id: UUID, resolver: ScopeGrantResolver):
    try:
        grants = resolver.resolve(user_id)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Access scope service unavailable") from exc
    if grants is None:
        raise HTTPException(status_code=503, detail="Access scope service unavailable")
    return tuple(grants)


class _ResolvedGrantResolver:
    """Avoid a second assignment query while retaining record narrowing checks."""

    def __init__(self, source: ScopeGrantResolver, grants, record_assigned=None):
        self.source = source
        self.grants = grants
        self.record_assigned = record_assigned

    def resolve(self, user_id: UUID):
        return self.grants

    def is_record_assigned(self, user_id: UUID, resource_type: str, record_id: UUID):
        if self.record_assigned is not None:
            return self.record_assigned
        return self.source.is_record_assigned(user_id, resource_type, record_id)
