import pytest

from ai_engine.core.exceptions import (
    AIEngineError,
    AIProviderError,
    AIConfigurationError,
    AIValidationError,
    AIUnavailableError,
    AIProviderTimeoutError,
)


def test_all_exceptions_inherit_from_base():
    exceptions = [
        AIProviderError,
        AIConfigurationError,
        AIValidationError,
        AIUnavailableError,
    ]

    for exception in exceptions:
        assert issubclass(exception, AIEngineError)


def test_provider_timeout_inherits_from_provider_error():
    assert issubclass(AIProviderTimeoutError, AIProviderError)


def test_base_exception_can_be_raised():
    with pytest.raises(AIEngineError):
        raise AIEngineError("Test AI error")


def test_provider_exception_can_be_raised():
    with pytest.raises(AIProviderError):
        raise AIProviderError("Provider unavailable")


def test_timeout_exception_can_be_raised():
    with pytest.raises(AIProviderTimeoutError):
        raise AIProviderTimeoutError("Provider timeout")
