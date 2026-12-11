"""Public authentication configuration endpoint for Entra ID SPA discovery."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.config.settings import AppSettings, get_settings
from app.schemas.api_schemas import AuthConfigResponse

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
