from types import SimpleNamespace

import pytest

from ai_engine.core.registry import AIProviderRegistry
from ai_engine.providers.mock import MockAIProvider
from ai_engine.core.exceptions import (
    AIConfigurationError,
    AIUnavailableError,
)


@pytest.fixture
def registry():
    return AIProviderRegistry()


def test_register_mock_provider(registry):
    registry.register("mock", MockAIProvider())
    assert registry.list_providers() == ("mock",)


def test_duplicate_provider_is_rejected(registry):
    registry.register("mock", MockAIProvider())

    with pytest.raises(AIConfigurationError):
        registry.register("mock", MockAIProvider())


def test_empty_provider_name_is_rejected(registry):
    with pytest.raises(AIConfigurationError):
        registry.register("  ", MockAIProvider())


def test_invalid_provider_instance_is_rejected(registry):
    with pytest.raises(AIConfigurationError):
        registry.register("mock", object())


def test_unknown_provider_is_rejected(registry, monkeypatch):
    monkeypatch.setattr(
        "ai_engine.core.registry.ai_settings",
        SimpleNamespace(enabled=True),
    )

    with pytest.raises(AIConfigurationError):
        registry.get("unknown")


def test_ai_disabled_blocks_provider_access(registry, monkeypatch):
    registry.register("mock", MockAIProvider())

    monkeypatch.setattr(
        "ai_engine.core.registry.ai_settings",
        SimpleNamespace(enabled=False),
    )

    with pytest.raises(AIUnavailableError):
        registry.get("mock")


def test_registered_provider_can_be_retrieved(registry, monkeypatch):
    provider = MockAIProvider()
    registry.register("mock", provider)

    monkeypatch.setattr(
        "ai_engine.core.registry.ai_settings",
        SimpleNamespace(enabled=True),
    )

    assert registry.get("mock") is provider


def test_provider_names_are_normalized(registry, monkeypatch):
    provider = MockAIProvider()
    registry.register("  MOCK  ", provider)

    monkeypatch.setattr(
        "ai_engine.core.registry.ai_settings",
        SimpleNamespace(enabled=True),
    )

    assert registry.get("mock") is provider


def test_list_providers_is_sorted(registry):
    registry.register("zeta", MockAIProvider())
    registry.register("alpha", MockAIProvider())

    assert registry.list_providers() == ("alpha", "zeta")


def test_clear_registry(registry):
    registry.register("mock", MockAIProvider())
    registry.clear()

    assert registry.list_providers() == ()
