from datetime import datetime
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, field_validator

class IssueCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=10000)
    issue_type: str = Field(default="unclassified", min_length=1, max_length=60)
    priority: Literal["low", "normal", "high", "critical"] = "normal"
    constituency_id: UUID
    area_id: UUID | None = None
    owner_department_id: UUID | None = None
    classification: Literal["internal", "confidential", "restricted"] = "internal"
    @field_validator("title", "issue_type", mode="before")
    @classmethod
    def clean_required(cls, value):
        if isinstance(value, str):
            value = value.strip()
            if not value: raise ValueError("Value must not be blank")
        return value
    @field_validator("description", mode="before")
    @classmethod
    def clean_description(cls, value):
        return value.strip() or None if isinstance(value, str) else value

class IssueUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=10000)
    issue_type: str | None = Field(default=None, min_length=1, max_length=60)
    priority: Literal["low", "normal", "high", "critical"] | None = None
    owner_department_id: UUID | None = None
    classification: Literal["internal", "confidential", "restricted"] | None = None

class IssueResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID; title: str; description: str | None; issue_type: str; status: str; priority: str
    classification: str; constituency_id: UUID; area_id: UUID | None; owner_department_id: UUID | None
    created_by_id: UUID; updated_by_id: UUID; version: int; created_at: datetime; updated_at: datetime

class IssueObservationCreate(BaseModel):
    observation_kind: Literal["reported_claim","official_statement","field_observation","media_report","administrative_update","counter_evidence","other"]
    claim_text: str = Field(min_length=1, max_length=10000)
    source_type: Literal["manual","news_item","document"] = "manual"
    source_record_id: UUID | None = None
    @field_validator("claim_text", mode="before")
    @classmethod
    def clean_claim(cls, value):
        if isinstance(value, str):
            value=value.strip()
            if not value: raise ValueError("Claim text must not be blank")
        return value

class IssueObservationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID; issue_id: UUID; observation_kind: str; claim_text: str; assessment: str
    source_type: str; source_record_id: UUID | None; created_by_id: UUID; reviewed_by_id: UUID | None
    reviewed_at: datetime | None; review_reason_code: str | None; review_rationale: str | None; created_at: datetime

class IssueTransitionRequest(BaseModel):
    to_status: Literal["triage","under_review","confirmed","action_required","monitoring","resolved","dismissed"]
    reason_code: str = Field(pattern=r"^[A-Z][A-Z0-9_]{2,59}$")
    rationale: str = Field(min_length=10, max_length=1000)
    expected_version: int = Field(ge=1)
    counter_evidence_reviewed: bool = False
    @field_validator("rationale", mode="before")
    @classmethod
    def clean_rationale(cls, value): return value.strip() if isinstance(value, str) else value


class IssueObservationReview(BaseModel):
    assessment: Literal["corroborates","contradicts","context_only","unsubstantiated","withdrawn"]
    reason_code: str = Field(pattern=r"^[A-Z][A-Z0-9_]{2,59}$")
    rationale: str = Field(min_length=10, max_length=1000)
    @field_validator("rationale", mode="before")
    @classmethod
    def clean_review_rationale(cls, value): return value.strip() if isinstance(value, str) else value


class IssueTaskLinkCreate(BaseModel):
    task_id: UUID
