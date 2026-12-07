"""Shared Azure OpenAI client factory avoiding duplicate configuration validation."""

from urllib.parse import urlsplit

from openai import AzureOpenAI

from app.config.settings import AppSettings
from app.core.exceptions import ExternalServiceError


def normalize_azure_openai_endpoint(endpoint: str) -> str:
    """Return base scheme+host URL so copied '/openai/v1' paths do not cause 404 errors."""
    cleaned = endpoint.strip()
    parsed = urlsplit(cleaned)
    if parsed.scheme and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}/"
    return cleaned


def create_azure_openai_client(settings: AppSettings, timeout: float = 25.0) -> AzureOpenAI:
    """Validate Azure OpenAI credentials and instantiate an AzureOpenAI SDK client."""
    if not settings.AZURE_OPENAI_ENDPOINT or not settings.AZURE_OPENAI_API_KEY:
        raise ExternalServiceError(
            "Azure OpenAI",
            "Endpoint or API key is not configured.",
        )
    return AzureOpenAI(
        azure_endpoint=normalize_azure_openai_endpoint(settings.AZURE_OPENAI_ENDPOINT),
        api_key=settings.AZURE_OPENAI_API_KEY,
        api_version=settings.AZURE_OPENAI_API_VERSION,
        timeout=timeout,
    )
