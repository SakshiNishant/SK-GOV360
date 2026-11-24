import inspect

import pytest

from ai_engine.core.contracts import AIRequest, AIResponse
from ai_engine.providers.base import BaseAIProvider


def test_base_provider_is_abstract():
    assert inspect.isabstract(BaseAIProvider)


def test_required_abstract_methods():
    assert BaseAIProvider.__abstractmethods__ == {
        "generate",
        "health_check",
    }


def test_base_provider_cannot_be_instantiated():
    with pytest.raises(TypeError):
        BaseAIProvider()


def test_concrete_provider_implements_interface():
    class FakeProvider(BaseAIProvider):
        async def generate(self, request: AIRequest) -> AIResponse:
            return AIResponse(
                request_id=request.request_id,
                content="Test response",
                language=request.language,
                provider="openai",
            )

        async def health_check(self) -> bool:
            return True

    provider = FakeProvider()
    assert isinstance(provider, BaseAIProvider)


def test_fake_provider_generate():
    class FakeProvider(BaseAIProvider):
        async def generate(self, request: AIRequest) -> AIResponse:
            return AIResponse(
                request_id=request.request_id,
                content="नमस्कार!",
                language=request.language,
                provider="openai",
            )

        async def health_check(self) -> bool:
            return True

    import asyncio

    provider = FakeProvider()
    request = AIRequest(
        request_id="provider-test-001",
        prompt="नमस्कार",
        language="mr",
    )

    response = asyncio.run(provider.generate(request))

    assert response.request_id == request.request_id
    assert response.content == "नमस्कार!"


def test_fake_provider_health_check():
    class FakeProvider(BaseAIProvider):
        async def generate(self, request: AIRequest) -> AIResponse:
            raise NotImplementedError

        async def health_check(self) -> bool:
            return True

    import asyncio

    provider = FakeProvider()
    assert asyncio.run(provider.health_check()) is True
