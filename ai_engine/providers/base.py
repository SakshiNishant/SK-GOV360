from abc import ABC, abstractmethod

from ai_engine.core.contracts import AIRequest, AIResponse


class BaseAIProvider(ABC):
    """Common interface for all AI providers."""

    @abstractmethod
    async def generate(self, request: AIRequest) -> AIResponse:
        """Generate an AI response for the given request."""
        raise NotImplementedError

    @abstractmethod
    async def health_check(self) -> bool:
        """Check whether the provider is available."""
        raise NotImplementedError
