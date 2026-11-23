
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class RoleCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=2000)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Role name must contain at least 2 characters")
        return value

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str | None) -> str | None:
        return value.strip() if value and value.strip() else None


class RoleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=2000)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Role name must contain at least 2 characters")
        return value

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str | None) -> str | None:
        return value.strip() if value and value.strip() else None


class RoleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    is_system_role: bool
    created_at: datetime


class PermissionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    description: str | None


class RolePermissionUpdate(BaseModel):
    permission_ids: list[int] = Field(max_length=100)

    @field_validator("permission_ids")
    @classmethod
    def validate_permission_ids(cls, value: list[int]) -> list[int]:
        if any(permission_id <= 0 for permission_id in value):
            raise ValueError("Permission IDs must be positive integers")

        if len(value) != len(set(value)):
            raise ValueError("Duplicate permission IDs are not allowed")

        return value


class RolePermissionResponse(BaseModel):
    role_id: int
    role_name: str
    permissions: list[PermissionResponse]
