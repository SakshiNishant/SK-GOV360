from ai_engine.core.config import AISettings, ai_settings
from ai_engine.core.registry import AIProviderRegistry
from ai_engine.providers.gemini import GeminiProvider
from ai_engine.providers.openai import OpenAIProvider


def build_ai_registry(
    settings: AISettings | None = None,
) -> AIProviderRegistry:
    """Build a registry containing all fully configured AI providers."""

    config = settings if settings is not None else ai_settings
    registry = AIProviderRegistry()

    # Never initialize provider clients while AI is disabled.
    if not config.enabled:
        return registry

    openai_configured = (
        config.openai_api_key is not None
        and bool(config.openai_model)
    )

    gemini_configured = (
        config.gemini_api_key is not None
        and bool(config.gemini_model)
    )

    if openai_configured:
        registry.register(
            "openai",
            OpenAIProvider(settings=config),
        )

    if gemini_configured:
        registry.register(
            "gemini",
            GeminiProvider(settings=config),
        )

    return registry
