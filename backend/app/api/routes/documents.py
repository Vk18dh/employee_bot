"""HR Administrator document management and ingestion endpoints."""

from typing import Annotated

import anyio
from fastapi import APIRouter, Depends, File, Form, UploadFile, status

from app.api.dependencies import get_document_service, get_hr_admin_user
from app.models.domain import UserContext
from app.schemas.api_schemas import (
    DeleteDocumentResponse,
    DocumentListResponse,
    IngestBatchResponse,
    IngestTriggerRequest,
    UploadDocumentResponse,
)
from app.services.document_service import DocumentService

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
