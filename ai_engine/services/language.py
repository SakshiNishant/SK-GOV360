from ai_engine.core.config import AILanguage, ai_settings
from ai_engine.core.exceptions import AIValidationError


class AILanguageService:
    """Handles supported AI languages."""

    def get_default_language(self) -> AILanguage:
        return ai_settings.default_language

    def get_supported_languages(self) -> tuple[str, ...]:
        return ai_settings.supported_languages

    def validate_language(self, language: str) -> AILanguage:
        normalized_language = language.strip().lower()

        if normalized_language not in ai_settings.supported_languages:
            raise AIValidationError(
                f"Unsupported language: {language}"
            )

        return normalized_language

    def resolve_language(
        self,
        language: str | None = None,
    ) -> AILanguage:
        if language is None or not language.strip():
            return self.get_default_language()

        return self.validate_language(language)
