from types import SimpleNamespace

import httpx2
from openai import APIConnectionError, APIError, APITimeoutError
from unittest.mock import AsyncMock

import httpx2
from openai import APITimeoutError, APIConnectionError, APIError

import pytest
from pydantic import SecretStr

from ai_engine.core.config import AISettings
from ai_engine.core.contracts import AIRequest
from ai_engine.core.exceptions import (
    AIConfigurationError,
    AIProviderError,
    AIProviderTimeoutError,
)
from ai_engine.providers.openai import OpenAIProvider


@pytest.fixture
def settings():
    return AISettings(
        _env_file=None,
        openai_api_key=SecretStr("test-api-key"),
        openai_model="test-model",
        request_timeout_seconds=15,
    )


@pytest.fixture
def ai_request():
    return AIRequest(
        request_id="test-ai_request-001",
        prompt="नमस्कार",
        language="mr",
        max_output_tokens=500,
    )


@pytest.fixture
def mock_client():
    client = SimpleNamespace()
    client.responses = SimpleNamespace()
    client.responses.create = AsyncMock()
    return client


@pytest.mark.anyio
async def test_openai_provider_generates_response(
    settings, ai_request, mock_client
):
    mock_client.responses.create.return_value = SimpleNamespace(
        output_text="नमस्कार! मी मदत करू शकतो.",
        usage=SimpleNamespace(
            input_tokens=10,
            output_tokens=20,
        ),
    )

    provider = OpenAIProvider(settings, mock_client)

    response = await provider.generate(ai_request)

    assert response.request_id == ai_request.request_id
    assert response.content == "नमस्कार! मी मदत करू शकतो."
    assert response.language == "mr"
    assert response.provider == "openai"
    assert response.input_tokens == 10
    assert response.output_tokens == 20

    mock_client.responses.create.assert_awaited_once_with(
        model="test-model",
        input="नमस्कार",
        max_output_tokens=500,
    )


@pytest.mark.anyio
async def test_openai_provider_handles_missing_usage(
    settings, ai_request, mock_client
):
    mock_client.responses.create.return_value = SimpleNamespace(
        output_text="Test response",
        usage=None,
    )

    provider = OpenAIProvider(settings, mock_client)

    response = await provider.generate(ai_request)

    assert response.input_tokens == 0
    assert response.output_tokens == 0


@pytest.mark.anyio
async def test_openai_provider_rejects_empty_response(
    settings, ai_request, mock_client
):
    mock_client.responses.create.return_value = SimpleNamespace(
        output_text="   ",
        usage=None,
    )

    provider = OpenAIProvider(settings, mock_client)

    with pytest.raises(AIProviderError):
        await provider.generate(ai_request)


def test_openai_provider_requires_api_key():
    settings = AISettings(
        _env_file=None,
        openai_model="test-model",
    )

    with pytest.raises(AIConfigurationError):
        OpenAIProvider(settings)


def test_openai_provider_requires_model():
    settings = AISettings(
        _env_file=None,
        openai_api_key=SecretStr("test-api-key"),
    )

    with pytest.raises(AIConfigurationError):
        OpenAIProvider(settings)


def test_openai_provider_requires_model_even_with_injected_client(
    settings, mock_client
):
    settings = AISettings(
        _env_file=None,
        openai_api_key=SecretStr("test-api-key"),
    )

    with pytest.raises(AIConfigurationError):
        OpenAIProvider(settings, mock_client)


def test_openai_provider_health_check(settings, mock_client):
    provider = OpenAIProvider(settings, mock_client)

    import asyncio

    assert asyncio.run(provider.health_check()) is True


def test_openai_provider_health_check_without_key(mock_client):
    settings = AISettings(
        _env_file=None,
        openai_model="test-model",
    )

    provider = OpenAIProvider.__new__(OpenAIProvider)
    provider.settings = settings
    provider.model = settings.openai_model
    provider.client = mock_client

    import asyncio

    assert asyncio.run(provider.health_check()) is False



@pytest.mark.anyio
async def test_openai_provider_handles_timeout(
    settings, ai_request, mock_client
):
    http_request = httpx2.Request(
        "POST",
        "https://api.openai.com/v1/responses",
    )
    mock_client.responses.create.side_effect = APITimeoutError(
        request=http_request
    )

    provider = OpenAIProvider(settings, mock_client)

    with pytest.raises(AIProviderTimeoutError):
        await provider.generate(ai_request)


@pytest.mark.anyio
async def test_openai_provider_handles_connection_error(
    settings, ai_request, mock_client
):
    http_request = httpx2.Request(
        "POST",
        "https://api.openai.com/v1/responses",
    )
    mock_client.responses.create.side_effect = APIConnectionError(
        message="Connection failed",
        request=http_request,
    )

    provider = OpenAIProvider(settings, mock_client)

    with pytest.raises(AIProviderError):
        await provider.generate(ai_request)


@pytest.mark.anyio
async def test_openai_provider_handles_api_error(
    settings, ai_request, mock_client
):
    http_request = httpx2.Request(
        "POST",
        "https://api.openai.com/v1/responses",
    )
    mock_client.responses.create.side_effect = APIError(
        "OpenAI server error",
        request=http_request,
        body=None,
    )

    provider = OpenAIProvider(settings, mock_client)

    with pytest.raises(AIProviderError):
        await provider.generate(ai_request)


@pytest.mark.anyio
async def test_openai_provider_handles_timeout(
    settings, ai_request, mock_client
):
    mock_client.responses.create.side_effect = APITimeoutError(
        request=httpx2.Request("POST", "https://api.openai.com/v1/responses")
    )
    provider = OpenAIProvider(settings, mock_client)

    with pytest.raises(AIProviderTimeoutError):
        await provider.generate(ai_request)


@pytest.mark.anyio
async def test_openai_provider_handles_connection_error(
    settings, ai_request, mock_client
):
    mock_client.responses.create.side_effect = APIConnectionError(
        message="Connection failed",
        request=httpx2.Request("POST", "https://api.openai.com/v1/responses")
    )
    provider = OpenAIProvider(settings, mock_client)

    with pytest.raises(AIProviderError, match="Could not connect to OpenAI"):
        await provider.generate(ai_request)


@pytest.mark.anyio
async def test_openai_provider_handles_api_error(
    settings, ai_request, mock_client
):
    mock_client.responses.create.side_effect = APIError(
        message="API failed",
        request=httpx2.Request("POST", "https://api.openai.com/v1/responses"),
        body=None
    )
    provider = OpenAIProvider(settings, mock_client)

    with pytest.raises(AIProviderError, match="OpenAI provider request failed"):
        await provider.generate(ai_request)
