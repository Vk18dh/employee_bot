"""Public authentication configuration endpoint for Entra ID SPA discovery."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import get_employee_user
from app.config.settings import AppSettings, get_settings
from app.core.security import ROLE_HR_ADMIN
from app.models.domain import UserContext
from app.schemas.api_schemas import AuthConfigResponse, AuthUserResponse

router = APIRouter(tags=["Auth"])


def _build_api_scope(audience: str, client_id: str) -> str:
    """Derive default delegated API scope URI for MSAL token acquisition."""
    base = (audience or (f"api://{client_id}" if client_id else "")).strip().rstrip("/")
    return f"{base}/access_as_user" if base else ""


@router.get("/auth/config", response_model=AuthConfigResponse)
def get_auth_config(
    settings: Annotated[AppSettings, Depends(get_settings)],
) -> AuthConfigResponse:
    """Return non-secret Entra ID login metadata so the frontend knows whether auth is active."""
    if not settings.AUTH_ENABLED:
        return AuthConfigResponse(auth_enabled=False)
    return AuthConfigResponse(
        auth_enabled=True,
        tenant_id=settings.ENTRA_TENANT_ID.strip(),
        client_id=settings.ENTRA_CLIENT_ID.strip(),
        audience=settings.ENTRA_AUDIENCE.strip(),
        scope=_build_api_scope(settings.ENTRA_AUDIENCE, settings.ENTRA_CLIENT_ID),
    )


@router.get("/auth/me", response_model=AuthUserResponse)
def get_current_user(
    user: Annotated[UserContext, Depends(get_employee_user)],
) -> AuthUserResponse:
    """Return current authenticated user's resolved roles and HR Admin flag."""
    return AuthUserResponse(
        user_id=user.user_id,
        roles=user.roles,
        is_hr_admin=ROLE_HR_ADMIN in user.roles,
        is_authenticated=user.is_authenticated,
    )
