from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class DepartmentCreate(BaseModel):
    code: str = Field(min_length=1, max_length=60)
    name_en: str = Field(min_length=1, max_length=200)
    name_mr: str | None = Field(default=None, max_length=200)
    name_hi: str | None = Field(default=None, max_length=200)
    department_type: str = Field(default="government", min_length=1, max_length=40)
    parent_id: UUID | None = None
    description: str | None = None

    @field_validator("code", "name_en", "department_type", mode="before")
    @classmethod
    def normalize_required(cls, value):
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("Field must not be blank")
        return value

    @field_validator("name_mr", "name_hi", mode="before")
    @classmethod
    def normalize_optional_names(cls, value):
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value


class DepartmentUpdate(BaseModel):
    name_en: str | None = Field(default=None, min_length=1, max_length=200)
    name_mr: str | None = Field(default=None, max_length=200)
    name_hi: str | None = Field(default=None, max_length=200)
    department_type: str | None = Field(default=None, min_length=1, max_length=40)
    parent_id: UUID | None = None
    description: str | None = None
    is_active: bool | None = None

    @field_validator("name_en", "department_type", mode="before")
    @classmethod
    def normalize_non_null_text(cls, value):
        if value is None:
            raise ValueError("Field cannot be null")
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("Field must not be blank")
        return value

    @field_validator("name_mr", "name_hi", mode="before")
    @classmethod
    def normalize_optional_names(cls, value):
        if isinstance(value, str):
            return value.strip() or None
        return value

    @field_validator("is_active", mode="before")
    @classmethod
    def reject_null_is_active(cls, value):
        if value is None:
            raise ValueError("is_active cannot be null")
        return value

    @model_validator(mode="after")
    def require_change(self):
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        return self


class DepartmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    name_en: str
    name_mr: str | None
    name_hi: str | None
    department_type: str
    parent_id: UUID | None
    description: str | None
    is_active: bool


class DepartmentOfficeCreate(BaseModel):
    department_id: UUID
    constituency_id: UUID
    area_id: UUID | None = None
    name_en: str = Field(min_length=1, max_length=200)
    name_mr: str | None = Field(default=None, max_length=200)
    name_hi: str | None = Field(default=None, max_length=200)
    address: str | None = None
    public_phone: str | None = Field(default=None, max_length=30)
    public_email: str | None = Field(default=None, max_length=255)

    @field_validator("name_en", mode="before")
    @classmethod
    def normalize_name(cls, value):
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("Field must not be blank")
        return value

    @field_validator("name_mr", "name_hi", "address", mode="before")
    @classmethod
    def normalize_optional_text(cls, value):
        if isinstance(value, str):
            return value.strip() or None
        return value


class DepartmentOfficeUpdate(BaseModel):
    name_en: str | None = Field(default=None, min_length=1, max_length=200)
    name_mr: str | None = Field(default=None, max_length=200)
    name_hi: str | None = Field(default=None, max_length=200)
    address: str | None = None
    public_phone: str | None = Field(default=None, max_length=30)
    public_email: str | None = Field(default=None, max_length=255)
    is_active: bool | None = None

    @field_validator("name_en", mode="before")
    @classmethod
    def normalize_required_name(cls, value):
        if value is None:
            raise ValueError("name_en cannot be null")
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("name_en must not be blank")
        return value

    @field_validator("name_mr", "name_hi", "address", "public_phone", "public_email", mode="before")
    @classmethod
    def normalize_optional_fields(cls, value):
        return value.strip() or None if isinstance(value, str) else value

    @field_validator("is_active", mode="before")
    @classmethod
    def reject_null_active(cls, value):
        if value is None:
            raise ValueError("is_active cannot be null")
        return value

    @model_validator(mode="after")
    def require_change(self):
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        return self


class DepartmentOfficeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    department_id: UUID
    constituency_id: UUID
    area_id: UUID | None
    name_en: str
    name_mr: str | None
    name_hi: str | None
    address: str | None
    public_phone: str | None
    public_email: str | None
    is_active: bool
