from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class OfficeTaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    description: str | None = Field(default=None, max_length=10000)
    constituency_id: UUID
    area_id: UUID | None = None
    department_id: UUID | None = None
    office_id: UUID | None = None
    assigned_to_id: UUID | None = None
    priority: Literal["low", "normal", "high", "urgent"] = "normal"
    due_at: datetime | None = None

    @field_validator("title", mode="before")
    @classmethod
    def normalize_title(cls, value):
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("Title must not be blank")
        return value

    @field_validator("description", mode="before")
    @classmethod
    def normalize_description(cls, value):
        return value.strip() or None if isinstance(value, str) else value

    @model_validator(mode="after")
    def office_requires_department(self):
        if self.office_id is not None and self.department_id is None:
            raise ValueError("An office task must identify its department")
        return self


class OfficeTaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=240)
    description: str | None = Field(default=None, max_length=10000)
    assigned_to_id: UUID | None = None
    priority: Literal["low", "normal", "high", "urgent"] | None = None
    status: Literal["open", "in_progress", "blocked", "completed", "closed", "cancelled"] | None = None
    due_at: datetime | None = None

    @field_validator("title", mode="before")
    @classmethod
    def normalize_title(cls, value):
        if value is None:
            raise ValueError("Title cannot be null")
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("Title must not be blank")
        return value

    @field_validator("priority", "status", mode="before")
    @classmethod
    def reject_null_enums(cls, value):
        if value is None:
            raise ValueError("Field cannot be null")
        return value

    @field_validator("description", mode="before")
    @classmethod
    def normalize_description(cls, value):
        return value.strip() or None if isinstance(value, str) else value

    @model_validator(mode="after")
    def require_change(self):
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        return self


class OfficeTaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    title: str
    description: str | None
    constituency_id: UUID
    area_id: UUID | None
    department_id: UUID | None
    office_id: UUID | None
    assigned_to_id: UUID | None
    created_by_id: UUID
    priority: str
    status: str
    due_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class OfficeTaskHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    task_id: UUID
    actor_id: UUID
    from_status: str | None
    to_status: str
    created_at: datetime


class OfficeTaskDocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    task_id: UUID
    document_id: UUID
    added_by_id: UUID
    created_at: datetime


class OfficeTaskAssignmentHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    task_id: UUID
    actor_id: UUID
    from_user_id: UUID | None
    to_user_id: UUID | None
    created_at: datetime


class OfficeTaskGrievanceLinkResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    task_id: UUID
    grievance_id: UUID
    added_by_id: UUID
    created_at: datetime
