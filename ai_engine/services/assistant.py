from ai_engine.core.contracts import AIRequest, AIResponse
from ai_engine.core.registry import AIProviderRegistry
from ai_engine.core.security import AIRequestSecurity


class AIAssistantService:
    """Coordinates secure AI requests with the registered provider."""

    def __init__(
        self,
        registry: AIProviderRegistry,
        security: AIRequestSecurity | None = None,
    ):
        self.registry = registry
        self.security = security or AIRequestSecurity()

    async def generate(self, request: AIRequest) -> AIResponse:
        validated_request = self.security.validate_request(request)

        provider = self.registry.get(validated_request.provider)

        response = await provider.generate(validated_request)

        return response
