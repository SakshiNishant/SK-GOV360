from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


class ConstituencyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    code: str = Field(min_length=1, max_length=50)
    district: str = Field(min_length=1, max_length=150)
    state: str = Field(default="Maharashtra", min_length=1, max_length=150)
    description: str | None = None

    @field_validator("name", "code", "district", "state", mode="before")
    @classmethod
    def normalize_required_text(cls, value):
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("Field must not be blank")
        return value


class ConstituencyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    district: str | None = Field(default=None, min_length=1, max_length=150)
    state: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = None
    is_active: bool | None = None

    @field_validator("name", "district", "state", mode="before")
    @classmethod
    def normalize_required_text(cls, value):
        if value is None:
            raise ValueError("Field cannot be null")
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("Field must not be blank")
        return value

    @model_validator(mode="after")
    def validate_patch(self):
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        return self


    @field_validator("is_active", mode="before")
    @classmethod
    def reject_null_is_active(cls, value):
        if value is None:
            raise ValueError("is_active cannot be null")
        return value


class ConstituencyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    code: str
    district: str
    state: str
    description: str | None
    is_active: bool


class AreaCreate(BaseModel):
    constituency_id: UUID
    name: str = Field(min_length=1, max_length=200)
    code: str = Field(min_length=1, max_length=50)
    area_type: Literal[
        "village", "gram_panchayat", "municipal_council", "ward", "other"
    ] = "village"
    parent_id: UUID | None = None

    @field_validator("name", "code", mode="before")
    @classmethod
    def normalize_required_text(cls, value):
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("Field must not be blank")
        return value


class AreaResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    constituency_id: UUID
    name: str
    code: str
    area_type: str
    parent_id: UUID | None
    is_active: bool
