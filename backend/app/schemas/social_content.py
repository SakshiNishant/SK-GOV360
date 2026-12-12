from datetime import datetime
from uuid import UUID
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

class ContentDraftCreate(BaseModel):
    title: str = Field(min_length=2,max_length=240)
    content_type: Literal["post","story","reel","carousel","video_script","press_note"]
    platform: Literal["facebook","instagram","x","youtube","whatsapp","print","generic"] = "generic"
    language: Literal["mr","hi","en"] = "mr"
    constituency_id: UUID
    body: str = Field(min_length=1,max_length=30000)
    @field_validator("title","body",mode="before")
    @classmethod
    def clean(cls,v): return v.strip() if isinstance(v,str) else v

class ContentDraftUpdate(BaseModel):
    title: str | None = Field(default=None,min_length=2,max_length=240)
    body: str = Field(min_length=1,max_length=30000)
    @field_validator("title","body",mode="before")
    @classmethod
    def clean(cls,v): return v.strip() if isinstance(v,str) else v

class ContentReview(BaseModel):
    decision: Literal["approved","rejected"]
    rationale: str = Field(min_length=10,max_length=1000)
    @field_validator("rationale",mode="before")
    @classmethod
    def clean(cls,v): return v.strip() if isinstance(v,str) else v

class ContentDraftResponse(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    id: UUID; title: str; content_type: str; platform: str; language: str; status: str
    constituency_id: UUID; created_by_id: UUID; current_version: int; approved_version: int | None
    created_at: datetime; updated_at: datetime

class ContentVersionResponse(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    id: UUID; draft_id: UUID; version: int; body: str; created_by_id: UUID; created_at: datetime

class ContentApprovalResponse(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    id: UUID; draft_id: UUID; version: int; decision: str; rationale: str; reviewed_by_id: UUID; reviewed_at: datetime
