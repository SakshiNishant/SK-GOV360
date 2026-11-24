import asyncio
from types import SimpleNamespace

import pytest

from ai_engine.core.contracts import AIRequest
from ai_engine.core.registry import AIProviderRegistry
from ai_engine.core.exceptions import AIUnavailableError
from ai_engine.providers.mock import MockAIProvider
from ai_engine.services.assistant import AIAssistantService


@pytest.fixture
def setup_service(monkeypatch):
    monkeypatch.setattr(
        "ai_engine.core.registry.ai_settings",
        SimpleNamespace(
            enabled=True,
            default_provider="mock",
        ),
    )

    registry = AIProviderRegistry()
    provider = MockAIProvider()
    registry.register("mock", provider)

    service = AIAssistantService(registry)

    return service, provider


def test_assistant_generates_marathi_response(setup_service):
    service, _ = setup_service

    request = AIRequest(
        request_id="assistant-mr-001",
        prompt="नमस्कार",
        language="mr",
    )

    response = asyncio.run(service.generate(request))

    assert response.language == "mr"
    assert response.provider == "mock"
    assert "नमस्कार" in response.content


def test_assistant_generates_english_response(setup_service):
    service, _ = setup_service

    request = AIRequest(
        request_id="assistant-en-001",
        prompt="Hello",
        language="en",
    )

    response = asyncio.run(service.generate(request))

    assert response.language == "en"
    assert response.provider == "mock"
    assert "Hello" in response.content


def test_assistant_preserves_request_id(setup_service):
    service, _ = setup_service

    request = AIRequest(
        request_id="assistant-id-001",
        prompt="Test",
    )

    response = asyncio.run(service.generate(request))

    assert response.request_id == request.request_id


def test_assistant_uses_registered_provider(setup_service):
    service, provider = setup_service

    request = AIRequest(
        request_id="assistant-provider-001",
        prompt="Test",
    )

    response = asyncio.run(service.generate(request))

    assert response.provider == "mock"
    assert isinstance(provider, MockAIProvider)


def test_assistant_respects_disabled_ai(monkeypatch):
    monkeypatch.setattr(
        "ai_engine.core.registry.ai_settings",
        SimpleNamespace(enabled=False),
    )

    registry = AIProviderRegistry()
    registry.register("mock", MockAIProvider())

    service = AIAssistantService(registry)

    request = AIRequest(
        request_id="assistant-disabled-001",
        prompt="Test",
    )

    with pytest.raises(AIUnavailableError):
        asyncio.run(service.generate(request))

def test_assistant_rejects_empty_prompt_before_provider_access(setup_service):
    service, _ = setup_service

    request = AIRequest(
        request_id="assistant-security-001",
        prompt="   ",
    )

    from ai_engine.core.exceptions import AIValidationError

    with pytest.raises(AIValidationError):
        asyncio.run(service.generate(request))
