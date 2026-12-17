"""Authentication, RBAC context, and MVP-to-Entra-ID security boundary."""

from functools import lru_cache
import hmac
from typing import Any, Protocol

import jwt
from jwt import PyJWKClient, PyJWTError

from app.config.settings import AppSettings, is_unresolved_keyvault_ref
from app.core.exceptions import AuthenticationError, AuthorizationError
from app.models.domain import UserContext

ROLE_EMPLOYEE = "employee"
ROLE_HR_ADMIN = "hr_admin"
_ENTRA_ADMIN_ROLE_ALIASES = frozenset({"hr_admin", "hr.admin", "hradmin"})


class AuthProvider(Protocol):
    """Protocol for pluggable authentication providers (MVP API key vs Entra ID JWT)."""

    def authenticate_employee(self, authorization_header: str | None) -> UserContext:
        """Resolve an employee principal from request headers."""

    def authenticate_admin(
        self,
        admin_api_key: str | None,
        authorization_header: str | None,
    ) -> UserContext:
        """Resolve and authorize an HR Administrator principal."""


class MvpAuthProvider:
    """Supports MVP open/API-key auth and Microsoft Entra ID JWT validation."""

    def __init__(self, settings: AppSettings) -> None:
        self._settings = settings

    def authenticate_employee(self, authorization_header: str | None) -> UserContext:
        """Resolve Employee UserContext via Entra ID JWT or MVP fallback."""
        if self._settings.AUTH_ENABLED:
            return _validate_entra_token(authorization_header, self._settings)
        return UserContext(user_id="mvp-employee", roles=[ROLE_EMPLOYEE], is_authenticated=False)

    def authenticate_admin(
        self,
        admin_api_key: str | None,
        authorization_header: str | None,
    ) -> UserContext:
        """Validate HR Admin privileges via Entra ID (when enabled) or X-Admin-API-Key."""
        if self._settings.AUTH_ENABLED:
            user = _validate_entra_token(authorization_header, self._settings)
            if ROLE_HR_ADMIN not in user.roles:
                raise AuthorizationError("HR Administrator role (HR.Admin) is required.")
            return user

        expected_key = self._settings.HR_ADMIN_API_KEY
        if is_unresolved_keyvault_ref(expected_key):
            raise AuthorizationError(
                "HR Admin Key Vault secret reference has not resolved; check Key Vault RBAC."
            )
        if not expected_key:
            raise AuthorizationError(
                "HR Admin API key is not configured on the server."
            )
        if not admin_api_key or not hmac.compare_digest(admin_api_key, expected_key):
            raise AuthorizationError("Invalid or missing HR Administrator API key.")

        return UserContext(
            user_id="mvp-hr-admin",
            roles=[ROLE_EMPLOYEE, ROLE_HR_ADMIN],
            is_authenticated=True,
        )


@lru_cache(maxsize=4)
def _get_jwk_client(tenant_id: str) -> PyJWKClient:
    """Return cached PyJWKClient for a Microsoft Entra ID tenant."""
    jwks_url = f"https://login.microsoftonline.com/{tenant_id}/discovery/v2.0/keys"
    return PyJWKClient(jwks_url, cache_keys=True)


def _allowed_audiences(settings: AppSettings) -> list[str]:
    """Return accepted audience values for the configured Entra ID app registration."""
    candidates = [
        value.strip()
        for value in (settings.ENTRA_AUDIENCE, settings.ENTRA_CLIENT_ID)
        if value and value.strip()
    ]
    return list(dict.fromkeys(candidates))


def _allowed_issuers(tenant_id: str) -> list[str]:
    """Return accepted Entra ID v2 and v1 issuer URLs for the tenant."""
    return [
        f"https://login.microsoftonline.com/{tenant_id}/v2.0",
        f"https://sts.windows.net/{tenant_id}/",
    ]


def _extract_roles(claims: dict[str, Any]) -> list[str]:
    """Map Entra App Roles claims into internal employee/hr_admin roles."""
    roles = [ROLE_EMPLOYEE]
    raw_roles = claims.get("roles")
    if isinstance(raw_roles, list):
        normalized = {str(role).strip().lower() for role in raw_roles}
        if normalized & _ENTRA_ADMIN_ROLE_ALIASES:
            roles.append(ROLE_HR_ADMIN)
    return roles


def _validate_entra_token(
    authorization_header: str | None,
    settings: AppSettings,
) -> UserContext:
    """Validate Microsoft Entra ID Bearer JWT signature, issuer, audience, and expiry."""
    if not authorization_header or not authorization_header.startswith("Bearer "):
        raise AuthenticationError("Missing Bearer token.")
    if not settings.ENTRA_TENANT_ID or not settings.ENTRA_CLIENT_ID:
        raise AuthenticationError("Microsoft Entra ID settings are incomplete.")

    token = authorization_header.removeprefix("Bearer ").strip()
    if not token:
        raise AuthenticationError("Missing Bearer token.")

    tenant_id = settings.ENTRA_TENANT_ID.strip()
    try:
        signing_key = _get_jwk_client(tenant_id).get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=_allowed_audiences(settings),
            issuer=_allowed_issuers(tenant_id),
        )
    except PyJWTError as exc:
        raise AuthenticationError("Invalid or expired Microsoft Entra ID token.") from exc

    user_id = str(claims.get("oid") or claims.get("sub") or "entra-user")
    return UserContext(
        user_id=user_id,
        roles=_extract_roles(claims),
        is_authenticated=True,
    )


def validate_event_grid_token(
    provided_token: str | None,
    settings: AppSettings,
) -> None:
    """Authorize Azure Event Grid webhook requests via shared secret token."""
    expected = settings.EVENT_GRID_WEBHOOK_TOKEN.strip().strip("\"'")
    if is_unresolved_keyvault_ref(expected):
        raise AuthorizationError(
            "Event Grid Key Vault secret reference has not resolved; check Key Vault RBAC."
        )
    if not expected:
        raise AuthorizationError("Event Grid webhook token is not configured on the server.")
    if not provided_token or not hmac.compare_digest(provided_token.strip(), expected):
        raise AuthorizationError("Invalid or missing Event Grid webhook token.")


def is_storage_validation_handshake(
    events: list[dict[str, Any]],
    settings: AppSettings,
) -> bool:
    """Return True when payload is solely an Event Grid SubscriptionValidationEvent."""
    token_val = settings.EVENT_GRID_WEBHOOK_TOKEN.strip()
    if not events or not token_val or is_unresolved_keyvault_ref(token_val):
        return False
    for event in events:
        if event.get("eventType") != "Microsoft.EventGrid.SubscriptionValidationEvent":
            return False
        data = event.get("data")
        if not isinstance(data, dict) or not str(data.get("validationCode") or "").strip():
            return False
        topic = str(event.get("topic") or "").lower()
        val_url = str(data.get("validationUrl") or "").lower()
        is_azure_eg = (
            "/providers/microsoft.storage/storageaccounts/" in topic
            or "/providers/microsoft.eventgrid/systemtopics/" in topic
            or ".eventgrid.azure.net/" in val_url
        )
        if not is_azure_eg:
            return False
    return True
