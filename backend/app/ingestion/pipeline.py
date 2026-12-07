"""End-to-end document ingestion orchestrator."""

from pathlib import Path

from app.config.settings import AppSettings
from app.core.exceptions import IngestionError
from app.core.logging import get_logger
from app.ingestion.blob_storage import BlobStorageClient
from app.ingestion.chunker import TextChunker
from app.ingestion.embedder import EmbeddingClient
from app.ingestion.extractors import SUPPORTED_EXTENSIONS, extract_segments
from app.ingestion.search_indexer import SearchIndexer
from app.models.domain import DocumentChunk, DocumentMetadata, IngestionItemResult
from app.utils.hashing import compute_sha256, slugify_document_id

logger = get_logger(__name__)


class IngestionPipeline:
    """Coordinates Blob read, parsing, chunking, embedding, and Azure AI Search indexing."""

    def __init__(
        self,
        settings: AppSettings,
        blob_client: BlobStorageClient,
        embedder: EmbeddingClient,
        indexer: SearchIndexer,
    ) -> None:
        self._blob_client = blob_client
        self._embedder = embedder
        self._indexer = indexer
        self._chunker = TextChunker(
            chunk_size_tokens=settings.CHUNK_SIZE_TOKENS,
            overlap_tokens=settings.CHUNK_OVERLAP_TOKENS,
        )

    def ingest_bytes(
        self,
        filename: str,
        raw_bytes: bytes,
        *,
        policy_category: str = "general",
        effective_date: str = "",
        force_reindex: bool = False,
    ) -> IngestionItemResult:
        """Ingest raw document bytes directly (used for uploads or local CLI runs)."""
        source_name = Path(filename).name
        doc_id = slugify_document_id(source_name)
        content_hash = compute_sha256(raw_bytes)

        self._indexer.ensure_index_exists()
        if not force_reindex and self._indexer.get_document_hash(doc_id) == content_hash:
            logger.info("Skipping unchanged document_id=%s", doc_id)
            return IngestionItemResult(
                document_id=doc_id,
                source_filename=source_name,
                status="skipped",
                content_hash=content_hash,
            )

        meta = DocumentMetadata(
            document_id=doc_id,
            source_filename=source_name,
            blob_path=filename,
            policy_category=policy_category or "general",
            effective_date=effective_date,
            content_hash=content_hash,
        )
        chunks = self._prepare_embedded_chunks(filename, raw_bytes, meta)
        deleted_count = self._indexer.delete_document_chunks(doc_id)
        indexed_count = self._indexer.upload_chunks(chunks)

        logger.info(
            "Indexed document_id=%s deleted_old=%d uploaded_new=%d",
            doc_id,
            deleted_count,
            indexed_count,
        )
        return IngestionItemResult(
            document_id=doc_id,
            source_filename=source_name,
            status="indexed",
            chunks_indexed=indexed_count,
            chunks_deleted=deleted_count,
            content_hash=content_hash,
        )

    def _prepare_embedded_chunks(
        self,
        filename: str,
        raw_bytes: bytes,
        meta: DocumentMetadata,
    ) -> list[DocumentChunk]:
        """Extract segments, split into chunks, and attach embeddings."""
        segments = extract_segments(filename, raw_bytes)
        chunks = self._chunker.chunk_segments(segments, meta)
        vectors = self._embedder.embed_texts([chunk.content for chunk in chunks])
        for chunk, vector in zip(chunks, vectors):
            chunk.content_vector = vector
        return chunks

    def ingest_from_blob(
        self,
        blob_name: str | None = None,
        force_reindex: bool = False,
    ) -> list[IngestionItemResult]:
        """Ingest one specified blob or all supported blobs in the private container."""
        if blob_name:
            blob_bytes = self._blob_client.download_blob(blob_name)
            return [
                self.ingest_bytes(
                    filename=blob_name,
                    raw_bytes=blob_bytes,
                    force_reindex=force_reindex,
                )
            ]

        results: list[IngestionItemResult] = []
        for blob in self._blob_client.list_blobs():
            if Path(blob.blob_name).suffix.lower() not in SUPPORTED_EXTENSIONS:
                continue
            try:
                raw_bytes = self._blob_client.download_blob(blob.blob_name)
                results.append(
                    self.ingest_bytes(
                        filename=blob.blob_name,
                        raw_bytes=raw_bytes,
                        policy_category=blob.metadata.get("policy_category", "general"),
                        effective_date=blob.metadata.get("effective_date", ""),
                        force_reindex=force_reindex,
                    )
                )
            except IngestionError as exc:
                logger.warning("Skipping invalid blob=%s error=%s", blob.blob_name, exc.message)
                results.append(
                    IngestionItemResult(
                        document_id=slugify_document_id(Path(blob.blob_name).name),
                        source_filename=Path(blob.blob_name).name,
                        status="failed",
                        error_message=exc.message,
                    )
                )
        return results
