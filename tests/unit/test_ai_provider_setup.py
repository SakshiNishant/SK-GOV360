from types import SimpleNamespace

import pytest

from ai_engine.core.provider_setup import build_ai_registry
from ai_engine.providers.mock import MockAIProvider


def make_settings(
    enabled=True,
    openai_key="fake-openai-key",
    openai_model="fake-openai-model",
    gemini_key="fake-gemini-key",
    gemini_model="fake-gemini-model",
):
    return SimpleNamespace(
        enabled=enabled,
        openai_api_key=openai_key,
        openai_model=openai_model,
        gemini_api_key=gemini_key,
        gemini_model=gemini_model,
    )


def test_registers_both_configured_providers(monkeypatch):
    import ai_engine.core.provider_setup as setup

    openai_provider = MockAIProvider()
    gemini_provider = MockAIProvider()

    monkeypatch.setattr(
        setup,
        "OpenAIProvider",
        lambda settings: openai_provider,
    )
    monkeypatch.setattr(
        setup,
        "GeminiProvider",
        lambda settings: gemini_provider,
    )

    registry = build_ai_registry(make_settings())

    assert registry.list_providers() == ("gemini", "openai")


def test_registers_only_openai_when_fully_configured(monkeypatch):
    import ai_engine.core.provider_setup as setup

    provider = MockAIProvider()

    monkeypatch.setattr(
        setup,
        "OpenAIProvider",
        lambda settings: provider,
    )

    registry = build_ai_registry(
        make_settings(
            gemini_key=None,
            gemini_model=None,
        )
    )

    assert registry.list_providers() == ("openai",)


def test_registers_only_gemini_when_fully_configured(monkeypatch):
    import ai_engine.core.provider_setup as setup

    provider = MockAIProvider()

    monkeypatch.setattr(
        setup,
        "GeminiProvider",
        lambda settings: provider,
    )

    registry = build_ai_registry(
        make_settings(
            openai_key=None,
            openai_model=None,
        )
    )

    assert registry.list_providers() == ("gemini",)


def test_disabled_ai_does_not_initialize_any_provider(monkeypatch):
    import ai_engine.core.provider_setup as setup

    def unexpected_initialization(settings):
        raise AssertionError("Provider must not initialize while AI is disabled.")

    monkeypatch.setattr(
        setup,
        "OpenAIProvider",
        unexpected_initialization,
    )
    monkeypatch.setattr(
        setup,
        "GeminiProvider",
        unexpected_initialization,
    )

    registry = build_ai_registry(
        make_settings(enabled=False)
    )

    assert registry.list_providers() == ()


@pytest.mark.parametrize(
    "provider_config",
    [
        {"openai_key": None, "openai_model": "fake-model"},
        {"openai_key": "fake-key", "openai_model": None},
        {"gemini_key": None, "gemini_model": "fake-model"},
        {"gemini_key": "fake-key", "gemini_model": None},
    ],
)
def test_incomplete_provider_configuration_is_skipped(
    monkeypatch,
    provider_config,
):
    import ai_engine.core.provider_setup as setup

    openai_provider = MockAIProvider()
    gemini_provider = MockAIProvider()

    monkeypatch.setattr(
        setup,
        "OpenAIProvider",
        lambda settings: openai_provider,
    )
    monkeypatch.setattr(
        setup,
        "GeminiProvider",
        lambda settings: gemini_provider,
    )

    settings = make_settings(**provider_config)
    registry = build_ai_registry(settings)

    if settings.openai_api_key is None or not settings.openai_model:
        assert "openai" not in registry.list_providers()

    if settings.gemini_api_key is None or not settings.gemini_model:
        assert "gemini" not in registry.list_providers()
