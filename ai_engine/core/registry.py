from ai_engine.core.config import ai_settings
from ai_engine.core.exceptions import (
    AIConfigurationError,
    AIUnavailableError,
)
from ai_engine.providers.base import BaseAIProvider


class AIProviderRegistry:
    """Registry for managing AI providers."""

    def __init__(self):
        self._providers: dict[str, BaseAIProvider] = {}

    def register(
        self,
        name: str,
        provider: BaseAIProvider,
    ) -> None:
        if not name or not name.strip():
            raise AIConfigurationError("Provider name cannot be empty.")

        if not isinstance(provider, BaseAIProvider):
            raise AIConfigurationError("Invalid AI provider instance.")

        normalized_name = name.strip().lower()

        if normalized_name in self._providers:
            raise AIConfigurationError(
                f"Provider '{normalized_name}' is already registered."
            )

        self._providers[normalized_name] = provider

    def get(self, name: str | None = None) -> BaseAIProvider:
        if not ai_settings.enabled:
            raise AIUnavailableError("AI Engine is currently disabled.")

        provider_name = name or ai_settings.default_provider
        normalized_name = provider_name.strip().lower()

        provider = self._providers.get(normalized_name)

        if provider is None:
            raise AIConfigurationError(
                f"Provider '{normalized_name}' is not registered."
            )

        return provider

    def list_providers(self) -> tuple[str, ...]:
        return tuple(sorted(self._providers.keys()))

    def clear(self) -> None:
        self._providers.clear()
