"""Unit tests for AppSettings and MVP/Entra security boundaries."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric import rsa
import jwt
import pytest

from app.config.settings import AppSettings
from app.core.exceptions import AuthenticationError, AuthorizationError
from app.core.security import (
    ROLE_EMPLOYEE,
    ROLE_HR_ADMIN,
    MvpAuthProvider,
    validate_event_grid_token,
)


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


@pytest.mark.unit
def test_entra_jwt_rs256_validation_and_role_enforcement() -> None:
    """Valid Entra RS256 JWTs resolve roles; expired/unauthorized tokens fail cleanly."""
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()
    tenant_id = "11111111-1111-1111-1111-111111111111"
    client_id = "22222222-2222-2222-2222-222222222222"

    settings = AppSettings(
        _env_file=None,
        AUTH_ENABLED=True,
        ENTRA_TENANT_ID=tenant_id,
        ENTRA_CLIENT_ID=client_id,
        ENTRA_AUDIENCE=f"api://{client_id}",
    )
    provider = MvpAuthProvider(settings)

    now = datetime.now(timezone.utc)
    employee_token = jwt.encode(
        {
            "oid": "emp-oid-1",
            "aud": f"api://{client_id}",
            "iss": f"https://login.microsoftonline.com/{tenant_id}/v2.0",
            "exp": now + timedelta(minutes=15),
            "roles": [],
        },
        private_key,
        algorithm="RS256",
    )
    admin_token = jwt.encode(
        {
            "oid": "hr-oid-9",
            "aud": client_id,
            "iss": f"https://sts.windows.net/{tenant_id}/",
            "exp": now + timedelta(minutes=15),
            "roles": ["HR.Admin"],
        },
        private_key,
        algorithm="RS256",
    )
    expired_token = jwt.encode(
        {
            "oid": "emp-oid-1",
            "aud": client_id,
            "iss": f"https://login.microsoftonline.com/{tenant_id}/v2.0",
            "exp": now - timedelta(minutes=5),
        },
        private_key,
        algorithm="RS256",
    )

    fake_jwk = SimpleNamespace(get_signing_key_from_jwt=lambda _tok: SimpleNamespace(key=public_key))
    with patch("app.core.security._get_jwk_client", return_value=fake_jwk):
        emp = provider.authenticate_employee(f"Bearer {employee_token}")
        assert emp.user_id == "emp-oid-1"
        assert emp.roles == [ROLE_EMPLOYEE]
        assert emp.is_authenticated is True

        with pytest.raises(AuthorizationError):
            provider.authenticate_admin(None, f"Bearer {employee_token}")

        admin = provider.authenticate_admin(None, f"Bearer {admin_token}")
        assert admin.user_id == "hr-oid-9"
        assert ROLE_HR_ADMIN in admin.roles

        with pytest.raises(AuthenticationError):
            provider.authenticate_employee(f"Bearer {expired_token}")


@pytest.mark.unit
def test_unresolved_keyvault_references_are_detected_and_rejected() -> None:
    """Unresolved @Microsoft.KeyVault(...) literals fail safely in settings and auth."""
    kv_ref = "@Microsoft.KeyVault(SecretUri=https://kv-hr.vault.azure.net/secrets/eg-token)"
    bad_settings = AppSettings(
        _env_file=None,
        AUTH_ENABLED=False,
        HR_ADMIN_API_KEY=kv_ref,
        EVENT_GRID_WEBHOOK_TOKEN=kv_ref,
    )
    assert bad_settings.has_unresolved_keyvault_refs() is True
    with pytest.raises(AuthorizationError):
        MvpAuthProvider(bad_settings).authenticate_admin(kv_ref, None)

    with pytest.raises(AuthorizationError):
        validate_event_grid_token(kv_ref, bad_settings)

    clean_settings = AppSettings(_env_file=None, EVENT_GRID_WEBHOOK_TOKEN="resolved-secret")
    assert clean_settings.has_unresolved_keyvault_refs() is False
