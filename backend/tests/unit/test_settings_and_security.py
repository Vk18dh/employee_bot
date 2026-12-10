"""Unit tests for AppSettings and MVP/Entra security boundaries."""

import pytest

from app.config.settings import AppSettings
from app.core.exceptions import AuthenticationError, AuthorizationError
from app.core.security import ROLE_EMPLOYEE, ROLE_HR_ADMIN, MvpAuthProvider


@pytest.mark.unit
def test_settings_overlap_validation() -> None:
    """Overlap tokens >= chunk size must raise ValueError."""
    with pytest.raises(ValueError):
        AppSettings(CHUNK_SIZE_TOKENS=200, CHUNK_OVERLAP_TOKENS=200)


@pytest.mark.unit
def test_settings_cors_origins_parsing() -> None:
    """Comma-separated origins should parse cleanly."""
    settings = AppSettings(ALLOWED_ORIGINS="http://localhost:8000, https://hr.example.com ")
    assert settings.cors_origins == ["http://localhost:8000", "https://hr.example.com"]


@pytest.mark.unit
def test_mvp_auth_employee_default() -> None:
    """In MVP mode (AUTH_ENABLED=false), employee routes resolve employee role."""
    settings = AppSettings(AUTH_ENABLED=False)
    user = MvpAuthProvider(settings).authenticate_employee(None)
    assert user.roles == [ROLE_EMPLOYEE]
    assert not user.is_authenticated


@pytest.mark.unit
def test_mvp_auth_admin_requires_valid_key() -> None:
    """Missing or mismatched X-Admin-API-Key must raise AuthorizationError."""
    settings = AppSettings(AUTH_ENABLED=False, HR_ADMIN_API_KEY="secret-admin-key")
    provider = MvpAuthProvider(settings)

    with pytest.raises(AuthorizationError):
        provider.authenticate_admin("wrong-key", None)

    admin = provider.authenticate_admin("secret-admin-key", None)
    assert ROLE_HR_ADMIN in admin.roles
    assert admin.is_authenticated


@pytest.mark.unit
def test_entra_mode_requires_bearer_token() -> None:
    """When AUTH_ENABLED=true, missing Bearer header raises AuthenticationError."""
    settings = AppSettings(AUTH_ENABLED=True, ENTRA_TENANT_ID="t1", ENTRA_CLIENT_ID="c1")
    with pytest.raises(AuthenticationError):
        MvpAuthProvider(settings).authenticate_employee(None)


@pytest.mark.unit
def test_keyless_managed_identity_configuration_readiness() -> None:
    """Managed Identity settings mark Blob, Search, and OpenAI configured without keys."""
    settings = AppSettings(
        _env_file=None,
        AZURE_USE_MANAGED_IDENTITY=True,
        AZURE_STORAGE_ACCOUNT_NAME="hrstorageacct",
        AZURE_SEARCH_ENDPOINT="https://hr-search.search.windows.net",
        AZURE_OPENAI_ENDPOINT="https://hr-openai.openai.azure.com/",
        AZURE_OPENAI_CHAT_DEPLOYMENT="gpt-4o-mini",
        AZURE_OPENAI_EMBEDDING_DEPLOYMENT="text-embedding-3-small",
    )
    assert settings.is_blob_configured() is True
    assert settings.is_search_configured() is True
    assert settings.is_openai_configured() is True

    missing_account = AppSettings(
        _env_file=None,
        AZURE_USE_MANAGED_IDENTITY=True,
        AZURE_STORAGE_CONNECTION_STRING="DefaultEndpointsProtocol=https;...",
    )
    assert missing_account.is_blob_configured() is False
