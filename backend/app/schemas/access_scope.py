from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


GeographyLevelInput = Literal["constituency", "district", "state"]
OrganizationLevelInput = Literal["department", "office"]


class ScopeAssignmentCreate(BaseModel):
    geography_level: GeographyLevelInput | None = None
    constituency_id: UUID | None = None
    geography_name: str | None = Field(default=None, min_length=1, max_length=150)
    organization_level: OrganizationLevelInput | None = None
    department_id: UUID | None = None
    office_id: UUID | None = None
    expires_at: datetime
    reason: str = Field(min_length=5, max_length=1000)

    @model_validator(mode="after")
    def validate_scope_shape(self):
        has_geography = self.geography_level is not None
        has_organization = self.organization_level is not None
        if not has_geography and not has_organization:
            raise ValueError("At least one explicit scope dimension is required")

        if self.geography_level == "constituency":
            if self.constituency_id is None or self.geography_name is not None:
                raise ValueError("Constituency scope requires constituency_id only")
        elif self.geography_level in {"district", "state"}:
            if self.geography_name is None or self.constituency_id is not None:
                raise ValueError("District/state scope requires geography_name only")
        elif self.constituency_id is not None or self.geography_name is not None:
            raise ValueError("Geography details require geography_level")

        if self.organization_level == "department":
            if self.department_id is None or self.office_id is not None:
                raise ValueError("Department scope requires department_id only")
        elif self.organization_level == "office":
            if self.office_id is None or self.department_id is not None:
                raise ValueError("Office scope requires office_id only")
        elif self.department_id is not None or self.office_id is not None:
            raise ValueError("Organization details require organization_level")

        if self.expires_at.tzinfo is None or self.expires_at.utcoffset() is None:
            raise ValueError("expires_at must include a timezone")
        normalized_reason = self.reason.strip()
        if len(normalized_reason) < 5:
            raise ValueError("A meaningful assignment reason is required")
        self.reason = normalized_reason
        if self.geography_name is not None:
            normalized_name = self.geography_name.strip()
            if not normalized_name:
                raise ValueError("geography_name must not be blank")
            self.geography_name = normalized_name
        return self


class ScopeAssignmentUpdate(BaseModel):
    expires_at: datetime

    @model_validator(mode="after")
    def validate_expiry_timezone(self):
        if self.expires_at.tzinfo is None or self.expires_at.utcoffset() is None:
            raise ValueError("expires_at must include a timezone")
        return self


class ScopeAssignmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    geography_level: str | None
    constituency_id: UUID | None
    geography_name: str | None
    organization_level: str | None
    department_id: UUID | None
    office_id: UUID | None
    reason: str
    granted_by_id: UUID
    updated_by_id: UUID | None
    revoked_by_id: UUID | None
    expires_at: datetime
    revoked_at: datetime | None
    created_at: datetime
    updated_at: datetime
