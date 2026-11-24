from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


AILanguage = Literal["mr", "hi", "en"]
AIProviderName = Literal["openai", "gemini"]


class AISettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="AI_",
        extra="ignore",
        case_sensitive=False,
    )

    enabled: bool = False

    default_provider: AIProviderName = "openai"
    default_language: AILanguage = "mr"

    supported_languages: tuple[str, ...] = ("mr", "hi", "en")

    max_input_characters: int = 12000
    request_timeout_seconds: int = 30
    usage_logging_enabled: bool = True

    openai_api_key: SecretStr | None = Field(
        default=None,
        validation_alias="OPENAI_API_KEY",
    )
    openai_model: str | None = Field(
        default=None,
        validation_alias="OPENAI_MODEL",
    )

    gemini_api_key: SecretStr | None = Field(
        default=None,
        validation_alias="GEMINI_API_KEY",
    )
    gemini_model: str | None = Field(
        default=None,
        validation_alias="GEMINI_MODEL",
    )


ai_settings = AISettings()
