from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

WorkStatus = Literal["planned", "in_progress", "on_hold", "completed", "closed", "cancelled"]
MilestoneStatus = Literal["pending", "in_progress", "completed", "skipped"]


class DevelopmentWorkCreate(BaseModel):
    title: str = Field(min_length=1, max_length=250)
    description: str | None = Field(default=None, max_length=20000)
    category: str = Field(min_length=1, max_length=80)
    location_description: str | None = Field(default=None, max_length=500)
    constituency_id: UUID
    area_id: UUID | None = None
    department_id: UUID | None = None
    office_id: UUID | None = None
    financial_year: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}$")
    estimated_cost: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)
    approved_budget: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)
    funding_source: str | None = Field(default=None, max_length=200)
    start_date: date | None = None
    expected_completion_date: date | None = None

    @field_validator("title", "category", mode="before")
    @classmethod
    def normalize_required(cls, value):
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("Field must not be blank")
        return value

    @field_validator("description", "location_description", "funding_source", mode="before")
    @classmethod
    def normalize_optional(cls, value):
        return value.strip() or None if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_dates_and_scope(self):
        if self.office_id is not None and self.department_id is None:
            raise ValueError("Office requires its department")
        if self.start_date and self.expected_completion_date and self.expected_completion_date < self.start_date:
            raise ValueError("Expected completion must not precede start date")
        return self


class DevelopmentWorkUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=250)
    description: str | None = Field(default=None, max_length=20000)
    category: str | None = Field(default=None, min_length=1, max_length=80)
    location_description: str | None = Field(default=None, max_length=500)
    department_id: UUID | None = None
    office_id: UUID | None = None
    financial_year: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}$")
    estimated_cost: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)
    approved_budget: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)
    funding_source: str | None = Field(default=None, max_length=200)
    start_date: date | None = None
    expected_completion_date: date | None = None
    actual_completion_date: date | None = None
    status: WorkStatus | None = None
    progress_percent: int | None = Field(default=None, ge=0, le=100)

    @field_validator("title", "category", mode="before")
    @classmethod
    def normalize_non_null_required(cls, value):
        if value is None:
            raise ValueError("Field cannot be null")
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("Field must not be blank")
        return value

    @field_validator("description", "location_description", "funding_source", mode="before")
    @classmethod
    def normalize_optional(cls, value):
        return value.strip() or None if isinstance(value, str) else value

    @field_validator("status", "progress_percent", mode="before")
    @classmethod
    def reject_null_control_fields(cls, value):
        if value is None:
            raise ValueError("Field cannot be null")
        return value

    @model_validator(mode="after")
    def validate_change(self):
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        return self


class DevelopmentWorkResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    title: str
    description: str | None
    category: str
    location_description: str | None
    constituency_id: UUID
    area_id: UUID | None
    department_id: UUID | None
    office_id: UUID | None
    district: str
    state: str
    created_by_id: UUID
    financial_year: str | None
    estimated_cost: Decimal | None
    approved_budget: Decimal | None
    funding_source: str | None
    start_date: date | None
    expected_completion_date: date | None
    actual_completion_date: date | None
    status: str
    progress_percent: int
    created_at: datetime
    updated_at: datetime


class WorkMilestoneCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    due_date: date | None = None

    @field_validator("title", mode="before")
    @classmethod
    def normalize_title(cls, value):
        value = value.strip() if isinstance(value, str) else value
        if not value:
            raise ValueError("Title must not be blank")
        return value

    @field_validator("description", mode="before")
    @classmethod
    def normalize_description(cls, value):
        return value.strip() or None if isinstance(value, str) else value


class WorkMilestoneUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    due_date: date | None = None
    status: MilestoneStatus | None = None

    @field_validator("title", mode="before")
    @classmethod
    def validate_title(cls, value):
        if value is None:
            raise ValueError("Title cannot be null")
        value = value.strip() if isinstance(value, str) else value
        if not value:
            raise ValueError("Title must not be blank")
        return value

    @field_validator("status", mode="before")
    @classmethod
    def validate_status(cls, value):
        if value is None:
            raise ValueError("Status cannot be null")
        return value

    @model_validator(mode="after")
    def require_change(self):
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        return self


class WorkMilestoneResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    work_id: UUID
    title: str
    description: str | None
    due_date: date | None
    status: str
    completed_at: datetime | None
    created_by_id: UUID
    created_at: datetime
    updated_at: datetime


class WorkStatusHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    work_id: UUID
    actor_id: UUID
    from_status: str | None
    to_status: str
    created_at: datetime


class WorkProgressHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    work_id: UUID
    actor_id: UUID
    from_progress: int
    to_progress: int
    created_at: datetime


class WorkDocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    work_id: UUID
    document_id: UUID
    added_by_id: UUID
    created_at: datetime


class WorkTaskLinkResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    work_id: UUID
    task_id: UUID
    linked_by_id: UUID
    created_at: datetime
