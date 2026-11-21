from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class UserCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    username: str = Field(min_length=3, max_length=100)
    email: str | None = Field(default=None, max_length=255)
    mobile: str | None = Field(default=None, max_length=20)
    password: str = Field(min_length=12, max_length=128)
    role_id: int


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    username: str
    email: str | None
    mobile: str | None
    is_active: bool
    is_super_admin: bool
    created_at: datetime


class UserStatusUpdate(BaseModel):
    is_active: bool
