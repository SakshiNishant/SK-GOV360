from datetime import datetime
import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class GrievanceCreate(BaseModel):
    constituency_id: UUID
    area_id: UUID | None = None
    department_id: UUID | None = None
    assigned_to_id: UUID | None = None
    category: str = Field(min_length=2, max_length=80, pattern=r"^[a-z][a-z0-9_]{1,79}$")
    priority: Literal["low", "normal", "high", "urgent"] = "normal"
    language: Literal["mr", "hi", "en"] = "mr"
    channel: Literal["office", "phone", "email", "whatsapp", "web", "other"] = "office"
    citizen_name: str = Field(min_length=1, max_length=120)
    citizen_mobile: str | None = Field(default=None, max_length=30)
    citizen_email: str | None = Field(default=None, max_length=254)
    subject: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=20000)

    @field_validator("citizen_name", "subject", "description", mode="before")
    @classmethod
    def normalize_required_text(cls, value):
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("Field must not be blank")
        return value

    @field_validator("citizen_mobile", mode="before")
    @classmethod
    def normalize_mobile(cls, value):
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("Mobile number must be text")
        value = value.strip()
        if not value:
            return None
        if not re.fullmatch(r"[0-9+()\s.-]+", value):
            raise ValueError("Invalid mobile number")
        normalized = "".join(char for char in value if char.isdigit() or char == "+")
        if normalized.count("+") > 1 or ("+" in normalized and not normalized.startswith("+")):
            raise ValueError("Invalid mobile number")
        digits = normalized.lstrip("+")
        if not digits.isdigit() or not 7 <= len(digits) <= 15:
            raise ValueError("Mobile number must contain 7 to 15 digits")
        return normalized

    @field_validator("citizen_email", mode="before")
    @classmethod
    def validate_email(cls, value):
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("Email address must be text")
        value = value.strip().lower()
        if not value:
            return None
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
            raise ValueError("Invalid email address")
        return value

    @model_validator(mode="after")
    def require_contact_channel(self):
        if not self.citizen_mobile and not self.citizen_email:
            raise ValueError("Provide a mobile number or email address")
        return self


class GrievanceUpdate(BaseModel):
    status: Literal[
        "triaged", "in_progress", "waiting_on_department", "resolved", "closed", "rejected"
    ] | None = None
    priority: Literal["low", "normal", "high", "urgent"] | None = None
    department_id: UUID | None = None
    assigned_to_id: UUID | None = None
    resolution_summary: str | None = Field(default=None, min_length=1, max_length=10000)

    @field_validator("status", "priority", mode="before")
    @classmethod
    def reject_null_status(cls, value):
        if value is None:
            raise ValueError("Field cannot be null")
        return value

    @field_validator("resolution_summary", mode="before")
    @classmethod
    def normalize_resolution(cls, value):
        if value is None:
            return None
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("Resolution summary must not be blank")
        return value

    @model_validator(mode="after")
    def require_change(self):
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        return self


class GrievanceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    reference_code: str
    constituency_id: UUID
    area_id: UUID | None
    department_id: UUID | None
    assigned_to_id: UUID | None
    created_by_id: UUID
    category: str
    priority: str
    status: str
    language: str
    channel: str
    created_at: datetime
    updated_at: datetime
    assigned_at: datetime | None
    resolved_at: datetime | None


class GrievanceContactResponse(BaseModel):
    citizen_name: str
    citizen_mobile: str | None
    citizen_email: str | None


class GrievanceContentResponse(BaseModel):
    subject: str
    description: str
    resolution_summary: str | None
