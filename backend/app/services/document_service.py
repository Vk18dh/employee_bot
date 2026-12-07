"""HR Administrator document management orchestration service."""

from pathlib import Path

from app.config.settings import AppSettings
from app.core.exceptions import DocumentNotFoundError, IngestionError
from app.ingestion.blob_storage import BlobStorageClient
from app.ingestion.extractors import SUPPORTED_EXTENSIONS
from app.ingestion.pipeline import IngestionPipeline
from app.ingestion.search_indexer import SearchIndexer
from app.schemas.api_schemas import (
    DeleteDocumentResponse,
    DocumentListResponse,
    DocumentSummarySchema,
    IngestBatchResponse,
    UploadDocumentResponse,
)


class DocumentService:
    """Coordinates HR document upload, listing, ingestion, and deletion."""

    def __init__(
        self,
        settings: AppSettings,
        blob_client: BlobStorageClient,
        indexer: SearchIndexer,
        ingestion_pipeline: IngestionPipeline,
    ) -> None:
        self._settings = settings
        self._blob_client = blob_client
        self._indexer = indexer
        self._ingestion_pipeline = ingestion_pipeline

    def list_documents(self) -> DocumentListResponse:
        """Return summary of all active indexed HR policy documents."""
        raw_docs = self._indexer.list_indexed_documents()
        summaries = [
            DocumentSummarySchema(
                document_id=str(doc["document_id"]),
                source_filename=str(doc["source_filename"]),
                policy_category=str(doc.get("policy_category", "general")),
                chunk_count=int(doc.get("chunk_count", 0)),
                effective_date=str(doc.get("effective_date", "")),
                ingested_at=str(doc.get("ingested_at", "")),
            )
            for doc in raw_docs
        ]
        return DocumentListResponse(documents=summaries, total=len(summaries))

    def upload_and_ingest(
        self,
        filename: str,
        raw_bytes: bytes,
        *,
        policy_category: str = "general",
        effective_date: str = "",
        force_reindex: bool = False,
    ) -> UploadDocumentResponse:
        """Validate uploaded policy file, store in private Blob, and index chunks."""
        safe_name = Path(filename).name
        ext = Path(safe_name).suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            allowed = ", ".join(sorted(SUPPORTED_EXTENSIONS))
            raise IngestionError(
                f"Unsupported file extension '{ext}'. Allowed: {allowed}."
            )
        if not raw_bytes:
            raise IngestionError("Uploaded file is empty.")
        if len(raw_bytes) > self._settings.MAX_UPLOAD_FILE_BYTES:
            raise IngestionError("Uploaded file exceeds maximum allowed size.")

        self._blob_client.upload_blob(
            blob_name=safe_name,
            data=raw_bytes,
            metadata={
                "policy_category": policy_category or "general",
                "effective_date": effective_date,
            },
        )
        result = self._ingestion_pipeline.ingest_bytes(
            filename=safe_name,
            raw_bytes=raw_bytes,
            policy_category=policy_category or "general",
            effective_date=effective_date,
            force_reindex=force_reindex,
        )
        return UploadDocumentResponse(
            document_id=result.document_id,
            source_filename=result.source_filename,
            status=result.status,
            chunks_indexed=result.chunks_indexed,
            chunks_deleted=result.chunks_deleted,
            content_hash=result.content_hash,
        )

    def trigger_ingestion(
        self,
        blob_name: str | None = None,
        force_reindex: bool = False,
    ) -> IngestBatchResponse:
        """Trigger ingestion from private Blob Storage into Azure AI Search."""
        items = self._ingestion_pipeline.ingest_from_blob(
            blob_name=blob_name,
            force_reindex=force_reindex,
        )
        processed = sum(1 for item in items if item.status == "indexed")
        skipped = sum(1 for item in items if item.status == "skipped")
        failed = sum(1 for item in items if item.status == "failed")

        return IngestBatchResponse(
            processed=processed,
            skipped=skipped,
            failed=failed,
            results=[
                {
                    "document_id": item.document_id,
                    "source_filename": item.source_filename,
                    "status": item.status,
                    "chunks_indexed": item.chunks_indexed,
                    "error": item.error_message,
                }
                for item in items
            ],
        )

    def delete_document(self, document_id: str) -> DeleteDocumentResponse:
        """Delete document chunks from Azure AI Search and matching blob if found."""
        indexed_docs = self._indexer.list_indexed_documents()
        matching = next(
            (doc for doc in indexed_docs if doc["document_id"] == document_id),
            None,
        )
        chunks_removed = self._indexer.delete_document_chunks(document_id)
        blob_deleted = False
        if matching and matching.get("source_filename"):
            blob_deleted = self._blob_client.delete_blob(str(matching["source_filename"]))

        if chunks_removed == 0 and not blob_deleted:
            raise DocumentNotFoundError(document_id)

        return DeleteDocumentResponse(
            document_id=document_id,
            status="deleted",
            chunks_removed=chunks_removed,
            blob_deleted=blob_deleted,
        )
