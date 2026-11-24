from dataclasses import dataclass
from typing import Literal


AILanguage = Literal["mr", "hi", "en"]
AIProviderName = Literal["openai", "gemini"]


@dataclass(frozen=True)
class AISettings:
    enabled: bool = False

    default_provider: AIProviderName = "openai"
    default_language: AILanguage = "mr"

    supported_languages: tuple[str, ...] = ("mr", "hi", "en")

    max_input_characters: int = 12000
    request_timeout_seconds: int = 30

    usage_logging_enabled: bool = True


ai_settings = AISettings()
