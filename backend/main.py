"""FastAPI application factory and ASGI entry point."""

from collections.abc import Awaitable, Callable
from pathlib import Path
import uuid

import fastapi
from fastapi import Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.router import build_api_router
from app.config.settings import AppSettings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.telemetry import configure_telemetry


def create_app(settings: AppSettings | None = None) -> fastapi.FastAPI:
    """Instantiate and configure the FastAPI application."""
    cfg = settings or get_settings()
    configure_logging(cfg.LOG_LEVEL)
    configure_telemetry(cfg)

    application = fastapi.FastAPI(
        title=cfg.APP_NAME,
        version=cfg.APP_VERSION,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-Admin-API-Key", "X-Request-ID"],
    )

    @application.middleware("http")
    async def attach_request_id(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        """Assign or propagate X-Request-ID header across every request."""
        req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = req_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = req_id
        return response

    register_exception_handlers(application)
    application.include_router(build_api_router(cfg.API_PREFIX))

    frontend_dir = Path(__file__).resolve().parent.parent / "frontend"
    if frontend_dir.exists() and (frontend_dir / "index.html").exists():
        application.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")

    return application


app = create_app()
