import pytest

from ai_engine.services.language import AILanguageService
from ai_engine.core.exceptions import AIValidationError


@pytest.fixture
def service():
    return AILanguageService()


def test_default_language_is_marathi(service):
    assert service.get_default_language() == "mr"


def test_supported_languages(service):
    assert service.get_supported_languages() == ("mr", "hi", "en")


def test_marathi_language_validation(service):
    assert service.validate_language("mr") == "mr"


def test_hindi_language_validation(service):
    assert service.validate_language("hi") == "hi"


def test_english_language_validation(service):
    assert service.validate_language("en") == "en"


def test_language_is_normalized(service):
    assert service.validate_language(" EN ") == "en"
    assert service.validate_language(" HI ") == "hi"


def test_unsupported_language_is_rejected(service):
    with pytest.raises(AIValidationError):
        service.validate_language("fr")


def test_empty_language_uses_default(service):
    assert service.resolve_language("") == "mr"


def test_none_language_uses_default(service):
    assert service.resolve_language(None) == "mr"


def test_explicit_language_is_resolved(service):
    assert service.resolve_language("en") == "en"
    assert service.resolve_language("hi") == "hi"


def test_invalid_language_resolution_is_rejected(service):
    with pytest.raises(AIValidationError):
        service.resolve_language("fr")
