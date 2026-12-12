from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class NewsSourceCreate(BaseModel):
    source_type: Literal["newspaper", "digital_news", "youtube", "facebook", "instagram", "x", "other"]
    name: str = Field(min_length=1, max_length=200)
    canonical_url: str = Field(min_length=8, max_length=2048)
    language: Literal["mr", "hi", "en", "unknown"] = "mr"

    @field_validator("name", mode="before")
    @classmethod
    def clean_name(cls, value):
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("Source name must not be blank")
        return value


class NewsSourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    source_type: str
    name: str
    canonical_url: str
    language: str
    is_active: bool
    created_by_id: UUID
    created_at: datetime


class NewsItemCreate(BaseModel):
    source_id: UUID
    url: str = Field(min_length=8, max_length=2048)
    headline: str = Field(min_length=1, max_length=500)
    summary: str | None = Field(default=None, max_length=4000)
    language: Literal["mr", "hi", "en", "unknown"] = "unknown"
    published_at: datetime | None = None
    constituency_id: UUID
    area_id: UUID | None = None

    @field_validator("headline", mode="before")
    @classmethod
    def clean_headline(cls, value):
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("Headline must not be blank")
        return value

    @field_validator("summary", mode="before")
    @classmethod
    def clean_summary(cls, value):
        return value.strip() or None if isinstance(value, str) else value


class NewsItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    source_id: UUID
    canonical_url: str
    headline: str
    summary: str | None
    language: str
    published_at: datetime | None
    constituency_id: UUID
    area_id: UUID | None
    status: str
    captured_by_id: UUID
    created_at: datetime


class NewsSourceUpdate(BaseModel):
    name: str = Field(default=None, min_length=1, max_length=200)
    language: Literal["mr", "hi", "en", "unknown"] = None
    is_active: bool = None

    @field_validator("name", mode="before")
    @classmethod
    def clean_update_name(cls, value):
        if value is None:
            return value
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("Source name must not be blank")
        return value


class NewsIngestionJobCreate(BaseModel):
    constituency_id: UUID
    area_id: UUID | None = None
    max_attempts: int = Field(default=3, ge=1, le=20)


class NewsIngestionJobAccepted(BaseModel):
    job_id: UUID
    status: Literal["queued"] = "queued"


class NewsIngestionJobCancelled(BaseModel):
    job_id: UUID
    status: Literal["cancelled"] = "cancelled"
