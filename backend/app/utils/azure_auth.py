"""Shared Azure credential resolution supporting Managed Identity (RBAC) and API keys."""

from collections.abc import Callable
from functools import lru_cache

from azure.core.credentials import AzureKeyCredential
from azure.identity import DefaultAzureCredential, get_bearer_token_provider

from app.config.settings import AppSettings
from app.core.exceptions import ExternalServiceError

_COGNITIVE_SERVICES_SCOPE = "https://cognitiveservices.azure.com/.default"


@lru_cache(maxsize=1)
def get_azure_credential() -> DefaultAzureCredential:
    """Return a cached DefaultAzureCredential for Managed Identity and local CLI auth."""
    return DefaultAzureCredential()


def get_openai_token_provider() -> Callable[[], str]:
    """Return an Entra ID bearer token provider scoped for Azure OpenAI."""
    return get_bearer_token_provider(get_azure_credential(), _COGNITIVE_SERVICES_SCOPE)


def resolve_search_credential(
    settings: AppSettings,
) -> AzureKeyCredential | DefaultAzureCredential:
    """Resolve Azure AI Search credential via API key or DefaultAzureCredential."""
    if not settings.AZURE_SEARCH_ENDPOINT:
        raise ExternalServiceError(
            "Azure AI Search",
            "Search endpoint is not configured.",
        )
    if not settings.AZURE_USE_MANAGED_IDENTITY and settings.AZURE_SEARCH_API_KEY:
        return AzureKeyCredential(settings.AZURE_SEARCH_API_KEY)
    return get_azure_credential()
