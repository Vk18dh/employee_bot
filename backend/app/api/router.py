"""Top-level FastAPI router assembling versioned endpoints."""

from fastapi import APIRouter

from app.api.routes import auth, chat, documents, feedback, health


def build_api_router(api_prefix: str = "/api/v1") -> APIRouter:
    """Create root API router with all feature route modules registered."""
    api_router = APIRouter(prefix=api_prefix)
    api_router.include_router(health.router)
    api_router.include_router(auth.router)
    api_router.include_router(chat.router)
    api_router.include_router(documents.router)
    api_router.include_router(feedback.router)
    return api_router
