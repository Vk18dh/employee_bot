"""Typed exception hierarchy and FastAPI exception handlers."""

from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.logging import get_logger

logger = get_logger(__name__)


class AppError(Exception):
    """Base domain exception for controlled API error translation."""

    def __init__(
        self,
        message: str,
        error_code: str = "INTERNAL_ERROR",
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        details: list[dict[str, str]] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.error_code = error_code
        self.status_code = status_code
        self.details = details or []


class ValidationAppError(AppError):
    """Raised when business-level input validation fails."""

    def __init__(self, message: str, details: list[dict[str, str]] | None = None) -> None:
        super().__init__(
            message=message,
            error_code="VALIDATION_ERROR",
            status_code=status.HTTP_400_BAD_REQUEST,
            details=details,
        )


class GuardrailViolationError(AppError):
    """Raised when an input or output violates safety guardrails."""

    def __init__(self, message: str, error_code: str = "GUARDRAIL_BLOCKED") -> None:
        super().__init__(
            message=message,
            error_code=error_code,
            status_code=status.HTTP_400_BAD_REQUEST,
        )


class AuthenticationError(AppError):
    """Raised when required authentication credentials are missing or invalid."""

    def __init__(self, message: str = "Authentication credentials are missing or invalid.") -> None:
        super().__init__(
            message=message,
            error_code="UNAUTHORIZED",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )


class AuthorizationError(AppError):
    """Raised when an authenticated principal lacks required permissions."""

    def __init__(self, message: str = "You do not have permission for this operation.") -> None:
        super().__init__(
            message=message,
            error_code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )


class DocumentNotFoundError(AppError):
    """Raised when a requested policy document does not exist."""

    def __init__(self, document_id: str) -> None:
        super().__init__(
            message=f"Policy document '{document_id}' was not found.",
            error_code="DOCUMENT_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )


class IngestionError(AppError):
    """Raised when document parsing, chunking, or indexing fails."""

    def __init__(self, message: str) -> None:
        super().__init__(
            message=message,
            error_code="INGESTION_ERROR",
            status_code=status.HTTP_400_BAD_REQUEST,
        )


class ExternalServiceError(AppError):
    """Raised when an upstream Azure service call fails or times out."""

    def __init__(self, service_name: str, message: str) -> None:
        super().__init__(
            message=f"Upstream service '{service_name}' failed: {message}",
            error_code="UPSTREAM_AZURE_ERROR",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )


def _build_error_payload(
    code: str,
    message: str,
    request_id: str,
    details: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Construct uniform ErrorResponse dictionary."""
    payload: dict[str, Any] = {
        "error": {
            "code": code,
            "message": message,
            "request_id": request_id,
        }
    }
    if details:
        payload["error"]["details"] = details
    return payload


def register_exception_handlers(app: FastAPI) -> None:
    """Attach centralized exception handlers to the FastAPI application."""

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        request_id = getattr(request.state, "request_id", "unknown")
        logger.warning(
            "Handled AppError: code=%s status=%s request_id=%s message=%s",
            exc.error_code,
            exc.status_code,
            request_id,
            exc.message,
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=_build_error_payload(exc.error_code, exc.message, request_id, exc.details),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        request_id = getattr(request.state, "request_id", "unknown")
        details = [
            {
                "field": ".".join(str(loc) for loc in err.get("loc", [])),
                "issue": err.get("msg", "Invalid value"),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=_build_error_payload(
                "VALIDATION_ERROR",
                "Request validation failed.",
                request_id,
                details,
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", "unknown")
        logger.exception("Unhandled error request_id=%s: %s", request_id, type(exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_build_error_payload(
                "INTERNAL_SERVER_ERROR",
                "An unexpected internal error occurred.",
                request_id,
            ),
        )
