"""Shared Azure OpenAI client factory avoiding duplicate configuration validation."""

from urllib.parse import urlsplit

from openai import AzureOpenAI

from app.config.settings import AppSettings
from app.core.exceptions import ExternalServiceError
from app.utils.azure_auth import get_openai_token_provider


def normalize_azure_openai_endpoint(endpoint: str) -> str:
    """Return base scheme+host URL so copied '/openai/v1' paths do not cause 404 errors."""
    cleaned = endpoint.strip()
    parsed = urlsplit(cleaned)
    if parsed.scheme and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}/"
    return cleaned


def create_azure_openai_client(settings: AppSettings, timeout: float = 25.0) -> AzureOpenAI:
    """Instantiate an AzureOpenAI SDK client using API key or Managed Identity RBAC."""
    if not settings.AZURE_OPENAI_ENDPOINT:
        raise ExternalServiceError(
            "Azure OpenAI",
            "Endpoint is not configured.",
        )

    normalized_endpoint = normalize_azure_openai_endpoint(settings.AZURE_OPENAI_ENDPOINT)
    if not settings.AZURE_USE_MANAGED_IDENTITY and settings.AZURE_OPENAI_API_KEY:
        return AzureOpenAI(
            azure_endpoint=normalized_endpoint,
            api_key=settings.AZURE_OPENAI_API_KEY,
            api_version=settings.AZURE_OPENAI_API_VERSION,
            timeout=timeout,
        )

    return AzureOpenAI(
        azure_endpoint=normalized_endpoint,
        azure_ad_token_provider=get_openai_token_provider(),
        api_version=settings.AZURE_OPENAI_API_VERSION,
        timeout=timeout,
    )
