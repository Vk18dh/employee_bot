"""Health and readiness endpoints."""

from typing import Annotated

import anyio
from fastapi import APIRouter, Depends, Response, status

from app.api.dependencies import get_health_service
from app.schemas.api_schemas import HealthResponse, ReadinessResponse
from app.services.health_service import HealthService

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("", response_model=HealthResponse, status_code=status.HTTP_200_OK)
async def liveness_check(
    health_service: Annotated[HealthService, Depends(get_health_service)],
) -> HealthResponse:
    """Return process liveness status."""
    return health_service.get_liveness()


@router.get("/ready", response_model=ReadinessResponse)
async def readiness_check(
    response: Response,
    health_service: Annotated[HealthService, Depends(get_health_service)],
) -> ReadinessResponse:
    """Verify connectivity to Blob Storage, Azure AI Search, and Azure OpenAI."""
    readiness = await anyio.to_thread.run_sync(health_service.get_readiness)
    if readiness.status != "ready":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return readiness
