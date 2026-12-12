from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator


class OfficeTaskFollowUpCreate(BaseModel):
    due_at: datetime
    assigned_to_id: UUID | None = None

    @field_validator("due_at")
    @classmethod
    def require_timezone(cls, value):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Follow-up due date must include a timezone")
        return value


class OfficeTaskFollowUpUpdate(BaseModel):
    status: Literal["completed", "cancelled"]


class OfficeTaskFollowUpResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    task_id: UUID
    due_at: datetime
    assigned_to_id: UUID | None
    created_by_id: UUID
    status: str
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime
