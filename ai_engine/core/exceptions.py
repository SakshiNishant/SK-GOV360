class AIEngineError(Exception):
    """Base exception for all AI engine errors."""


class AIProviderError(AIEngineError):
    """Raised when an AI provider fails."""


class AIConfigurationError(AIEngineError):
    """Raised when AI configuration is invalid."""


class AIValidationError(AIEngineError):
    """Raised when an AI request fails validation."""


class AIUnavailableError(AIEngineError):
    """Raised when the AI engine is disabled or unavailable."""


class AIProviderTimeoutError(AIProviderError):
    """Raised when an AI provider request times out."""
