"""Azure OpenAI chat completion client wrapper."""

from openai import APIConnectionError, APIError, APITimeoutError, AzureOpenAI, RateLimitError

from app.config.settings import AppSettings
from app.core.exceptions import ExternalServiceError
from app.models.domain import TokenUsage
from app.utils.openai_factory import create_azure_openai_client
from app.utils.retry import execute_with_retry

_RETRYABLE_CHAT_ERRORS = (RateLimitError, APITimeoutError, APIConnectionError)


class LLMClient:
    """Executes deterministic grounded chat completions via Azure OpenAI."""

    def __init__(self, settings: AppSettings) -> None:
        self._settings = settings
        self._client: AzureOpenAI | None = None

    def _get_client(self) -> AzureOpenAI:
        """Lazily initialize AzureOpenAI chat client."""
        if self._client is None:
            self._client = create_azure_openai_client(self._settings, timeout=30.0)
        return self._client

    def generate(self, messages: list[dict[str, str]]) -> tuple[str, TokenUsage]:
        """Call Azure OpenAI Chat Completions and return text + token usage."""
        if not self._settings.AZURE_OPENAI_CHAT_DEPLOYMENT:
            raise ExternalServiceError(
                "Azure OpenAI",
                "Chat deployment name is not configured.",
            )

        client = self._get_client()
        try:
            response = execute_with_retry(
                lambda: client.chat.completions.create(
                    model=self._settings.AZURE_OPENAI_CHAT_DEPLOYMENT,
                    messages=messages,  # type: ignore[arg-type]
                    temperature=self._settings.LLM_TEMPERATURE,
                    max_tokens=self._settings.LLM_MAX_TOKENS,
                ),
                _RETRYABLE_CHAT_ERRORS,
                "azure_openai_chat",
            )
        except APIError as exc:
            raise ExternalServiceError("Azure OpenAI Chat", str(exc)) from exc

        content = (response.choices[0].message.content or "").strip() if response.choices else ""
        usage = TokenUsage(
            prompt_tokens=response.usage.prompt_tokens if response.usage else 0,
            completion_tokens=response.usage.completion_tokens if response.usage else 0,
            total_tokens=response.usage.total_tokens if response.usage else 0,
        )
        return content, usage

    def check_configured(self) -> bool:
        """Return True if chat & embedding deployments and credentials are configured."""
        return self._settings.is_openai_configured()
