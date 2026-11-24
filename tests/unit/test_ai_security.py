import pytest

from ai_engine.core.contracts import AIRequest
from ai_engine.core.exceptions import AIValidationError
from ai_engine.core.security import AIRequestSecurity


@pytest.fixture
def security():
    return AIRequestSecurity()


def test_valid_marathi_request(security):
    request = AIRequest(
        request_id="security-mr-001",
        prompt="नमस्कार",
        language="mr",
    )

    assert security.validate_request(request) is request


def test_valid_hindi_request(security):
    request = AIRequest(
        request_id="security-hi-001",
        prompt="नमस्ते",
        language="hi",
    )

    assert security.validate_request(request) is request


def test_valid_english_request(security):
    request = AIRequest(
        request_id="security-en-001",
        prompt="Hello",
        language="en",
    )

    assert security.validate_request(request) is request


def test_empty_prompt_is_rejected(security):
    request = AIRequest(
        request_id="security-empty-001",
        prompt="   ",
    )

    with pytest.raises(AIValidationError):
        security.validate_request(request)


def test_prompt_over_character_limit_is_rejected(security, monkeypatch):
    from types import SimpleNamespace
    import ai_engine.core.security as security_module

    monkeypatch.setattr(
        security_module,
        "ai_settings",
        SimpleNamespace(
            max_input_characters=5,
            supported_languages=("mr", "hi", "en"),
        ),
    )

    request = AIRequest(
        request_id="security-limit-001",
        prompt="A" * 6,
    )

    with pytest.raises(AIValidationError):
        security.validate_request(request)


def test_prompt_at_character_limit_is_accepted(security):
    request = AIRequest(
        request_id="security-limit-002",
        prompt="A" * 12000,
    )

    assert security.validate_request(request) is request


def test_invalid_request_object_is_rejected(security):
    with pytest.raises(AIValidationError):
        security.validate_request("invalid request")


def test_request_content_is_preserved(security):
    request = AIRequest(
        request_id="security-preserve-001",
        prompt="नमस्कार",
        language="mr",
    )

    validated = security.validate_request(request)

    assert validated.prompt == "नमस्कार"
    assert validated.request_id == "security-preserve-001"
    assert validated.language == "mr"
