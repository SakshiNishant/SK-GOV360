import pytest
from pydantic import ValidationError

from ai_engine.core.contracts import AIRequest, AIResponse


def test_valid_marathi_request():
    request = AIRequest(
        request_id="req-001",
        prompt="नमस्कार",
        language="mr",
    )
    assert request.language == "mr"


def test_valid_hindi_request():
    request = AIRequest(
        request_id="req-hi-001",
        prompt="नमस्ते",
        language="hi",
    )
    assert request.language == "hi"


def test_valid_english_request():
    request = AIRequest(
        request_id="req-002",
        prompt="Hello",
        language="en",
    )
    assert request.language == "en"


def test_default_request_values():
    request = AIRequest(
        request_id="req-003",
        prompt="Test prompt",
    )
    assert request.language == "mr"
    assert request.provider is None
    assert request.max_output_tokens == 1000


def test_empty_prompt_is_rejected():
    with pytest.raises(ValidationError):
        AIRequest(request_id="req-004", prompt="")


def test_invalid_language_is_rejected():
    with pytest.raises(ValidationError):
        AIRequest(
            request_id="req-005",
            prompt="Test",
            language="fr",
        )


def test_invalid_provider_is_rejected():
    with pytest.raises(ValidationError):
        AIRequest(
            request_id="req-006",
            prompt="Test",
            provider="unknown",
        )


def test_output_token_limit_is_enforced():
    with pytest.raises(ValidationError):
        AIRequest(
            request_id="req-007",
            prompt="Test",
            max_output_tokens=9000,
        )


def test_extra_request_field_is_rejected():
    with pytest.raises(ValidationError):
        AIRequest(
            request_id="req-008",
            prompt="Test",
            admin_override=True,
        )


def test_valid_ai_response():
    response = AIResponse(
        request_id="req-009",
        content="नमस्कार!",
        language="mr",
        provider="openai",
    )
    assert response.content == "नमस्कार!"


def test_valid_hindi_ai_response():
    response = AIResponse(
        request_id="req-hi-001",
        content="नमस्ते!",
        language="hi",
        provider="mock",
    )
    assert response.language == "hi"


def test_negative_token_count_is_rejected():
    with pytest.raises(ValidationError):
        AIResponse(
            request_id="req-010",
            content="Test",
            language="en",
            provider="gemini",
            input_tokens=-1,
        )
