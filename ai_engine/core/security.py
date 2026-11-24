from ai_engine.core.config import ai_settings
from ai_engine.core.contracts import AIRequest
from ai_engine.core.exceptions import AIValidationError


class AIRequestSecurity:
    """Validates AI requests before provider execution."""

    def validate_request(self, request: AIRequest) -> AIRequest:
        if not isinstance(request, AIRequest):
            raise AIValidationError("Invalid AI request object.")

        if not request.prompt.strip():
            raise AIValidationError("AI prompt cannot be empty.")

        if len(request.prompt) > ai_settings.max_input_characters:
            raise AIValidationError(
                "AI prompt exceeds the maximum character limit."
            )

        if request.language not in ai_settings.supported_languages:
            raise AIValidationError(
                f"Unsupported AI language: {request.language}"
            )

        return request
