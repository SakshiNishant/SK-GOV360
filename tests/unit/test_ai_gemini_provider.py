from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx2
import pytest
from google.genai import errors
from pydantic import SecretStr

from ai_engine.core.config import AISettings
from ai_engine.core.contracts import AIRequest
from ai_engine.core.exceptions import (
    AIConfigurationError,
    AIProviderError,
    AIProviderTimeoutError,
)
from ai_engine.providers.gemini import GeminiProvider


@pytest.fixture
def settings():
    return AISettings(
        _env_file=None,
        gemini_api_key=SecretStr("test-api-key"),
        gemini_model="test-model",
        request_timeout_seconds=15,
    )


@pytest.fixture
def ai_request():
    return AIRequest(
        request_id="test-gemini-001",
        prompt="नमस्कार",
        language="mr",
        max_output_tokens=500,
    )


@pytest.fixture
def mock_client():
    client = SimpleNamespace()
    client.aio = SimpleNamespace()
    client.aio.models = SimpleNamespace()
    client.aio.models.generate_content = AsyncMock()
    return client


@pytest.mark.anyio
async def test_gemini_provider_generates_response(
    settings, ai_request, mock_client
):
    mock_client.aio.models.generate_content.return_value = SimpleNamespace(
        text="नमस्कार! मी मदत करू शकतो.",
        usage_metadata=SimpleNamespace(
            prompt_token_count=10,
            candidates_token_count=20,
        ),
    )

    provider = GeminiProvider(settings, mock_client)
    response = await provider.generate(ai_request)

    assert response.request_id == ai_request.request_id
    assert response.content == "नमस्कार! मी मदत करू शकतो."
    assert response.language == "mr"
    assert response.provider == "gemini"
    assert response.input_tokens == 10
    assert response.output_tokens == 20

    mock_client.aio.models.generate_content.assert_awaited_once()


@pytest.mark.anyio
async def test_gemini_provider_handles_missing_usage(
    settings, ai_request, mock_client
):
    mock_client.aio.models.generate_content.return_value = SimpleNamespace(
        text="Test response",
        usage_metadata=None,
    )

    provider = GeminiProvider(settings, mock_client)
    response = await provider.generate(ai_request)

    assert response.input_tokens == 0
    assert response.output_tokens == 0


@pytest.mark.anyio
async def test_gemini_provider_rejects_empty_response(
    settings, ai_request, mock_client
):
    mock_client.aio.models.generate_content.return_value = SimpleNamespace(
        text="   ",
        usage_metadata=None,
    )

    provider = GeminiProvider(settings, mock_client)

    with pytest.raises(AIProviderError, match="empty response"):
        await provider.generate(ai_request)


def test_gemini_provider_requires_api_key():
    settings = AISettings(
        _env_file=None,
        gemini_model="test-model",
    )

    with pytest.raises(AIConfigurationError):
        GeminiProvider(settings)


def test_gemini_provider_requires_model():
    settings = AISettings(
        _env_file=None,
        gemini_api_key=SecretStr("test-api-key"),
    )

    with pytest.raises(AIConfigurationError):
        GeminiProvider(settings)


def test_gemini_provider_requires_model_with_injected_client(
    settings, mock_client
):
    settings = AISettings(
        _env_file=None,
        gemini_api_key=SecretStr("test-api-key"),
    )

    with pytest.raises(AIConfigurationError):
        GeminiProvider(settings, mock_client)


def test_gemini_provider_health_check(settings, mock_client):
    import asyncio

    provider = GeminiProvider(settings, mock_client)

    assert asyncio.run(provider.health_check()) is True


def test_gemini_provider_health_check_without_key(mock_client):
    import asyncio

    settings = AISettings(
        _env_file=None,
        gemini_model="test-model",
    )

    provider = GeminiProvider.__new__(GeminiProvider)
    provider.settings = settings
    provider.model = settings.gemini_model
    provider.client = mock_client

    assert asyncio.run(provider.health_check()) is False


@pytest.mark.anyio
async def test_gemini_provider_handles_timeout(
    settings, ai_request, mock_client
):
    mock_client.aio.models.generate_content.side_effect = (
        httpx2.ReadTimeout(
            "Request timed out",
            request=httpx2.Request(
                "POST", "https://generativelanguage.googleapis.com/"
            ),
        )
    )

    provider = GeminiProvider(settings, mock_client)

    with pytest.raises(AIProviderTimeoutError):
        await provider.generate(ai_request)


@pytest.mark.anyio
async def test_gemini_provider_handles_connection_error(
    settings, ai_request, mock_client
):
    mock_client.aio.models.generate_content.side_effect = (
        httpx2.ConnectError(
            "Connection failed",
            request=httpx2.Request(
                "POST", "https://generativelanguage.googleapis.com/"
            ),
        )
    )

    provider = GeminiProvider(settings, mock_client)

    with pytest.raises(AIProviderError, match="Could not connect to Gemini"):
        await provider.generate(ai_request)


@pytest.mark.anyio
async def test_gemini_provider_handles_api_error(
    settings, ai_request, mock_client
):
    mock_client.aio.models.generate_content.side_effect = errors.APIError(
        code=500,
        response_json={"error": {"message": "API failed"}},
    )

    provider = GeminiProvider(settings, mock_client)

    with pytest.raises(
        AIProviderError,
        match="Gemini provider request failed",
    ):
        await provider.generate(ai_request)
