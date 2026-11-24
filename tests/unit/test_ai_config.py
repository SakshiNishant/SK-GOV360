from ai_engine.core.config import ai_settings


def test_ai_is_disabled_by_default():
    assert ai_settings.enabled is False


def test_default_provider_is_openai():
    assert ai_settings.default_provider == "openai"


def test_default_language_is_marathi():
    assert ai_settings.default_language == "mr"


def test_supported_languages_are_marathi_hindi_and_english():
    assert ai_settings.supported_languages == ("mr", "hi", "en")


def test_ai_input_limit_is_positive():
    assert ai_settings.max_input_characters > 0


def test_ai_timeout_is_positive():
    assert ai_settings.request_timeout_seconds > 0
