import asyncio

from ai_engine.core.contracts import AIRequest
from ai_engine.providers.mock import MockAIProvider


def test_mock_provider_marathi_response():
    provider = MockAIProvider()

    request = AIRequest(
        request_id="mock-mr-001",
        prompt="नमस्कार",
        language="mr",
    )

    response = asyncio.run(provider.generate(request))

    assert "हा Mock AI प्रतिसाद आहे" in response.content
    assert "नमस्कार" in response.content
    assert response.language == "mr"


def test_mock_provider_english_response():
    provider = MockAIProvider()

    request = AIRequest(
        request_id="mock-en-001",
        prompt="Hello",
        language="en",
    )

    response = asyncio.run(provider.generate(request))

    assert "This is a Mock AI response" in response.content
    assert "Hello" in response.content
    assert response.language == "en"


def test_mock_provider_preserves_request_id():
    provider = MockAIProvider()

    request = AIRequest(
        request_id="mock-id-001",
        prompt="Test",
    )

    response = asyncio.run(provider.generate(request))

    assert response.request_id == "mock-id-001"


def test_mock_provider_identifies_itself_correctly():
    provider = MockAIProvider()

    request = AIRequest(
        request_id="mock-provider-001",
        prompt="Test",
    )

    response = asyncio.run(provider.generate(request))

    assert response.provider == "mock"


def test_mock_provider_token_counts():
    provider = MockAIProvider()

    request = AIRequest(
        request_id="mock-token-001",
        prompt="Test",
    )

    response = asyncio.run(provider.generate(request))

    assert response.input_tokens == 0
    assert response.output_tokens == 0


def test_mock_provider_health_check():
    provider = MockAIProvider()

    result = asyncio.run(provider.health_check())

    assert result is True

def test_mock_provider_hindi_response():
    provider = MockAIProvider()

    request = AIRequest(
        request_id="mock-hi-001",
        prompt="नमस्ते",
        language="hi",
    )

    response = asyncio.run(provider.generate(request))

    assert "यह Mock AI उत्तर है" in response.content
    assert "नमस्ते" in response.content
    assert response.language == "hi"
    assert response.provider == "mock"

def test_mock_provider_hindi_response():
    provider = MockAIProvider()

    request = AIRequest(
        request_id="mock-hi-001",
        prompt="नमस्ते",
        language="hi",
    )

    response = asyncio.run(provider.generate(request))

    assert "यह Mock AI उत्तर है" in response.content
    assert "नमस्ते" in response.content
    assert response.language == "hi"
    assert response.provider == "mock"
