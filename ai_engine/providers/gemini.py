import httpx2
from google import genai
from google.genai import errors
from google.genai.types import GenerateContentConfig

from ai_engine.core.config import AISettings, ai_settings
from ai_engine.core.contracts import AIRequest, AIResponse
from ai_engine.core.exceptions import (
    AIConfigurationError,
    AIProviderError,
    AIProviderTimeoutError,
)
from ai_engine.providers.base import BaseAIProvider


class GeminiProvider(BaseAIProvider):
    """Asynchronous Gemini provider using the Google GenAI SDK."""

    def __init__(
        self,
        settings: AISettings | None = None,
        client=None,
    ):
        self.settings = settings or ai_settings
        self.model = self.settings.gemini_model
        api_key = self.settings.gemini_api_key

        if client is None:
            if api_key is None:
                raise AIConfigurationError(
                    "Gemini API key is not configured."
                )
            if not self.model:
                raise AIConfigurationError(
                    "Gemini model is not configured."
                )

            self.client = genai.Client(
                api_key=api_key.get_secret_value()
            )
        else:
            if not self.model:
                raise AIConfigurationError(
                    "Gemini model is not configured."
                )
            self.client = client

    async def generate(self, request: AIRequest) -> AIResponse:
        try:
            response = await self.client.aio.models.generate_content(
                model=self.model,
                contents=request.prompt,
                config=GenerateContentConfig(
                    max_output_tokens=request.max_output_tokens,
                ),
            )

            content = getattr(response, "text", None)

            if not isinstance(content, str) or not content.strip():
                raise AIProviderError(
                    "Gemini returned an empty response."
                )

            usage = getattr(response, "usage_metadata", None)

            input_tokens = (
                getattr(usage, "prompt_token_count", 0) or 0
            )
            output_tokens = (
                getattr(usage, "candidates_token_count", 0) or 0
            )

            return AIResponse(
                request_id=request.request_id,
                content=content,
                language=request.language,
                provider="gemini",
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )

        except (
            httpx2.TimeoutException,
        ) as exc:
            raise AIProviderTimeoutError(
                "Gemini request timed out."
            ) from exc

        except (
            httpx2.ConnectError,
        ) as exc:
            raise AIProviderError(
                "Could not connect to Gemini."
            ) from exc

        except errors.APIError as exc:
            raise AIProviderError(
                "Gemini provider request failed."
            ) from exc

    async def health_check(self) -> bool:
        return (
            bool(self.model)
            and self.settings.gemini_api_key is not None
        )
