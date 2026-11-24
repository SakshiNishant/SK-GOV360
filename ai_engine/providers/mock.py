from ai_engine.core.contracts import AIRequest, AIResponse
from ai_engine.providers.base import BaseAIProvider


class MockAIProvider(BaseAIProvider):
    """Local mock provider for testing without external API calls."""

    async def generate(self, request: AIRequest) -> AIResponse:
        if request.language == "mr":
            content = f"हा Mock AI प्रतिसाद आहे. तुमचा संदेश: {request.prompt}"

        elif request.language == "hi":
            content = f"यह Mock AI उत्तर है। आपका संदेश: {request.prompt}"

        else:
            content = f"This is a Mock AI response. Your message: {request.prompt}"

        return AIResponse(
            request_id=request.request_id,
            content=content,
            language=request.language,
            provider="mock",
            input_tokens=0,
            output_tokens=0,
        )

    async def health_check(self) -> bool:
        return True
