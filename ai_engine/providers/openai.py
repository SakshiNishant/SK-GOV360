from openai import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    AsyncOpenAI,
)

from ai_engine.core.config import AISettings, ai_settings
from ai_engine.core.contracts import AIRequest, AIResponse
from ai_engine.core.exceptions import (
    AIConfigurationError,
    AIProviderError,
    AIProviderTimeoutError,
)
from ai_engine.providers.base import BaseAIProvider


class OpenAIProvider(BaseAIProvider):
    """Asynchronous OpenAI provider using the Responses API."""

    def __init__(
        self,
        settings: AISettings | None = None,
        client: AsyncOpenAI | None = None,
    ):
        self.settings = settings or ai_settings

        self.model = self.settings.openai_model

        api_key = self.settings.openai_api_key

        if client is None:
            if api_key is None:
                raise AIConfigurationError(
                    "OpenAI API key is not configured."
                )

            if not self.model:
                raise AIConfigurationError(
                    "OpenAI model is not configured."
                )

            self.client = AsyncOpenAI(
                api_key=api_key.get_secret_value(),
                timeout=self.settings.request_timeout_seconds,
            )
        else:
            if not self.model:
                raise AIConfigurationError(
                    "OpenAI model is not configured."
                )

            self.client = client

    async def generate(self, request: AIRequest) -> AIResponse:
        try:
            response = await self.client.responses.create(
                model=self.model,
                input=request.prompt,
                max_output_tokens=request.max_output_tokens,
            )

            content = getattr(response, "output_text", None)

            if not isinstance(content, str) or not content.strip():
                raise AIProviderError(
                    "OpenAI returned an empty response."
                )

            usage = getattr(response, "usage", None)

            input_tokens = getattr(usage, "input_tokens", 0) or 0
            output_tokens = getattr(usage, "output_tokens", 0) or 0

            return AIResponse(
                request_id=request.request_id,
                content=content,
                language=request.language,
                provider="openai",
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )

        except APITimeoutError as exc:
            raise AIProviderTimeoutError(
                "OpenAI request timed out."
            ) from exc

        except APIConnectionError as exc:
            raise AIProviderError(
                "Could not connect to OpenAI."
            ) from exc

        except APIError as exc:
            raise AIProviderError(
                "OpenAI provider request failed."
            ) from exc

    async def health_check(self) -> bool:
        return (
            bool(self.model)
            and self.settings.openai_api_key is not None
        )
