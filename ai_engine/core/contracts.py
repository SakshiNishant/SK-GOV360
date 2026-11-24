from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


AILanguage = Literal["mr", "hi", "en"]
AIProviderName = Literal["openai", "gemini"]
AIResponseProviderName = Literal["openai", "gemini", "mock"]


class AIRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str = Field(min_length=1, max_length=100)
    prompt: str = Field(min_length=1, max_length=12000)
    language: AILanguage = "mr"
    provider: AIProviderName | None = None
    max_output_tokens: int = Field(default=1000, ge=1, le=8000)


class AIResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str = Field(min_length=1, max_length=100)
    content: str
    language: AILanguage
    provider: AIResponseProviderName
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
