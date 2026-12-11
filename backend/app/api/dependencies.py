"""FastAPI dependency injection providers and security dependencies."""

from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, Header, Query, Request

from app.config.settings import AppSettings, get_settings
from app.core.security import MvpAuthProvider, validate_event_grid_token
from app.guardrails.input_guardrails import InputGuardrail
from app.guardrails.output_guardrails import OutputGuardrail
from app.ingestion.blob_storage import BlobStorageClient
from app.ingestion.embedder import EmbeddingClient
from app.ingestion.pipeline import IngestionPipeline
from app.ingestion.search_indexer import SearchIndexer
from app.models.domain import UserContext
from app.rag.llm_client import LLMClient
from app.rag.pipeline import RAGPipeline
from app.retrieval.search_retriever import SearchRetriever
from app.services.chat_service import ChatService
from app.services.document_service import DocumentService
from app.services.feedback_service import FeedbackService
from app.services.health_service import HealthService


@dataclass(frozen=True)
class ServiceContainer:
    """Singleton container holding pooled Azure clients and stateless services."""

    chat_service: ChatService
    document_service: DocumentService
    feedback_service: FeedbackService
    health_service: HealthService


@lru_cache(maxsize=1)
def get_service_container() -> ServiceContainer:
    """Build and cache singleton service instances from validated AppSettings."""
    settings = get_settings()
    blob_client = BlobStorageClient(settings)
    embedder = EmbeddingClient(settings)
    indexer = SearchIndexer(settings)
    retriever = SearchRetriever(settings, embedder)
    llm_client = LLMClient(settings)

    rag_pipeline = RAGPipeline(settings, retriever, llm_client)
    ingestion_pipeline = IngestionPipeline(settings, blob_client, embedder, indexer)

    return ServiceContainer(
        chat_service=ChatService(
            input_guardrail=InputGuardrail(settings),
            output_guardrail=OutputGuardrail(),
            rag_pipeline=rag_pipeline,
        ),
        document_service=DocumentService(
            settings=settings,
            blob_client=blob_client,
            indexer=indexer,
            ingestion_pipeline=ingestion_pipeline,
        ),
        feedback_service=FeedbackService(),
        health_service=HealthService(
            settings=settings,
            blob_client=blob_client,
            retriever=retriever,
            llm_client=llm_client,
        ),
    )


def get_request_id(request: Request) -> str:
    """Return correlation request ID attached by middleware."""
    return str(getattr(request.state, "request_id", "unknown"))


def get_employee_user(
    settings: Annotated[AppSettings, Depends(get_settings)],
    authorization: Annotated[str | None, Header()] = None,
) -> UserContext:
    """Authenticate and resolve Employee UserContext."""
    return MvpAuthProvider(settings).authenticate_employee(authorization)


def get_hr_admin_user(
    settings: Annotated[AppSettings, Depends(get_settings)],
    x_admin_api_key: Annotated[str | None, Header(alias="X-Admin-API-Key")] = None,
    authorization: Annotated[str | None, Header()] = None,
) -> UserContext:
    """Authenticate and authorize HR Administrator UserContext."""
    return MvpAuthProvider(settings).authenticate_admin(x_admin_api_key, authorization)


def verify_event_grid_webhook(
    settings: Annotated[AppSettings, Depends(get_settings)],
    token: Annotated[str | None, Query()] = None,
    x_eventgrid_token: Annotated[str | None, Header(alias="X-EventGrid-Token")] = None,
) -> None:
    """Authorize Azure Event Grid webhook calls via query/header token."""
    validate_event_grid_token(token or x_eventgrid_token, settings)


def get_chat_service(
    container: Annotated[ServiceContainer, Depends(get_service_container)],
) -> ChatService:
    """Provide ChatService instance."""
    return container.chat_service


def get_document_service(
    container: Annotated[ServiceContainer, Depends(get_service_container)],
) -> DocumentService:
    """Provide DocumentService instance."""
    return container.document_service


def get_feedback_service(
    container: Annotated[ServiceContainer, Depends(get_service_container)],
) -> FeedbackService:
    """Provide FeedbackService instance."""
    return container.feedback_service


def get_health_service(
    container: Annotated[ServiceContainer, Depends(get_service_container)],
) -> HealthService:
    """Provide HealthService instance."""
    return container.health_service
