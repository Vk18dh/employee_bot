"""Authentication, RBAC context, and MVP-to-Entra-ID security boundary."""

import hmac
from typing import NoReturn, Protocol

from app.config.settings import AppSettings
from app.core.exceptions import AuthenticationError, AuthorizationError
from app.models.domain import UserContext

ROLE_EMPLOYEE = "employee"
ROLE_HR_ADMIN = "hr_admin"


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
    """MVP authentication provider using open internal employee access and Admin API key."""

    def __init__(self, settings: AppSettings) -> None:
        self._settings = settings

    def authenticate_employee(self, authorization_header: str | None) -> UserContext:
        """Return default Employee UserContext in MVP mode (AUTH_ENABLED=false)."""
        if self._settings.AUTH_ENABLED:
            _validate_entra_token(authorization_header, self._settings)
        return UserContext(user_id="mvp-employee", roles=[ROLE_EMPLOYEE], is_authenticated=False)

    def authenticate_admin(
        self,
        admin_api_key: str | None,
        authorization_header: str | None,
    ) -> UserContext:
        """Validate HR Admin privileges via Entra ID (when enabled) or X-Admin-API-Key."""
        if self._settings.AUTH_ENABLED:
            _validate_entra_token(authorization_header, self._settings)

        expected_key = self._settings.HR_ADMIN_API_KEY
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


def _validate_entra_token(
    authorization_header: str | None,
    settings: AppSettings,
) -> NoReturn:
    """Validate Microsoft Entra ID Bearer JWT when AUTH_ENABLED=true.

    Full JWKS signature verification is implemented in the production Entra ID phase.
    """
    if not authorization_header or not authorization_header.startswith("Bearer "):
        raise AuthenticationError("Missing Bearer token.")
    if not settings.ENTRA_TENANT_ID or not settings.ENTRA_CLIENT_ID:
        raise AuthenticationError("Microsoft Entra ID settings are incomplete.")
    raise AuthenticationError(
        "Microsoft Entra ID JWT validation requires production OIDC verifier activation."
    )
