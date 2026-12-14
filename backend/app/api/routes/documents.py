"""HR Administrator document management and ingestion endpoints."""

from typing import Annotated, Any

import anyio
from fastapi import (
    APIRouter,
    Body,
    Depends,
    File,
    Form,
    Header,
    Query,
    Response,
    UploadFile,
    status,
)

from app.api.dependencies import (
    get_document_service,
    get_hr_admin_user,
)
from app.config.settings import AppSettings, get_settings
from app.core.logging import get_logger
from app.core.security import is_storage_validation_handshake, validate_event_grid_token
from app.models.domain import UserContext
from app.schemas.api_schemas import (
    DeleteDocumentResponse,
    DocumentListResponse,
    IngestBatchResponse,
    IngestTriggerRequest,
    UploadDocumentResponse,
)
from app.services.document_service import DocumentService

logger = get_logger(__name__)
router = APIRouter(prefix="/documents", tags=["Documents (HR Admin)"])


@router.get("", response_model=DocumentListResponse, status_code=status.HTTP_200_OK)
async def list_documents(
    _admin: Annotated[UserContext, Depends(get_hr_admin_user)],
    doc_service: Annotated[DocumentService, Depends(get_document_service)],
) -> DocumentListResponse:
    """List active indexed HR policy documents."""
    return await anyio.to_thread.run_sync(doc_service.list_documents)


@router.post(
    "/upload",
    response_model=UploadDocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    _admin: Annotated[UserContext, Depends(get_hr_admin_user)],
    doc_service: Annotated[DocumentService, Depends(get_document_service)],
    file: Annotated[UploadFile, File(...)],
    policy_category: Annotated[str, Form()] = "general",
    effective_date: Annotated[str, Form()] = "",
    force_reindex: Annotated[bool, Form()] = False,
) -> UploadDocumentResponse:
    """Upload a policy file to private Blob Storage and ingest into Azure AI Search."""
    raw_bytes = await file.read()
    return await anyio.to_thread.run_sync(
        lambda: doc_service.upload_and_ingest(
            file.filename or "uploaded_policy.txt",
            raw_bytes,
            policy_category=policy_category,
            effective_date=effective_date,
            force_reindex=force_reindex,
        )
    )


@router.post("/ingest", response_model=IngestBatchResponse, status_code=status.HTTP_200_OK)
async def ingest_documents(
    payload: IngestTriggerRequest,
    _admin: Annotated[UserContext, Depends(get_hr_admin_user)],
    doc_service: Annotated[DocumentService, Depends(get_document_service)],
) -> IngestBatchResponse:
    """Trigger batch or single-blob ingestion from private Blob Storage."""
    return await anyio.to_thread.run_sync(
        doc_service.trigger_ingestion,
        payload.blob_name,
        payload.force_reindex,
    )


@router.delete(
    "/{document_id}",
    response_model=DeleteDocumentResponse,
    status_code=status.HTTP_200_OK,
)
async def delete_document(
    document_id: str,
    _admin: Annotated[UserContext, Depends(get_hr_admin_user)],
    doc_service: Annotated[DocumentService, Depends(get_document_service)],
) -> DeleteDocumentResponse:
    """Delete a policy document from Azure AI Search and Azure Blob Storage."""
    return await anyio.to_thread.run_sync(doc_service.delete_document, document_id)


@router.options("/events/blob-created", status_code=status.HTTP_200_OK)
async def validate_cloudevents_webhook(
    webhook_request_origin: Annotated[str | None, Header(alias="WebHook-Request-Origin")] = None,
) -> Response:
    """Respond to CloudEvents v1.0 abuse-protection OPTIONS handshake."""
    headers = {"WebHook-Allowed-Rate": "*"}
    if webhook_request_origin:
        headers["WebHook-Allowed-Origin"] = webhook_request_origin
    return Response(status_code=status.HTTP_200_OK, headers=headers)


@router.post("/events/blob-created", status_code=status.HTTP_200_OK)
async def handle_blob_event_grid_webhook(
    settings: Annotated[AppSettings, Depends(get_settings)],
    doc_service: Annotated[DocumentService, Depends(get_document_service)],
    payload: Annotated[list[dict[str, Any]] | dict[str, Any], Body(...)],
    token: Annotated[str | None, Query()] = None,
    x_eventgrid_token: Annotated[str | None, Header(alias="X-EventGrid-Token")] = None,
) -> dict[str, str | int]:
    """Receive Azure Event Grid Storage notifications to auto-index or delete policy blobs."""
    events = payload if isinstance(payload, list) else [payload]
    provided_token = token or x_eventgrid_token
    event_types = [str(item.get("eventType") or item.get("type") or "") for item in events]
    logger.info(
        "Event Grid webhook received events=%d types=%s has_token=%s",
        len(events),
        ",".join(event_types),
        bool(provided_token),
    )
    if is_storage_validation_handshake(events, settings):
        return await anyio.to_thread.run_sync(doc_service.handle_event_grid_events, events)
    validate_event_grid_token(provided_token, settings)
    return await anyio.to_thread.run_sync(doc_service.handle_event_grid_events, events)
