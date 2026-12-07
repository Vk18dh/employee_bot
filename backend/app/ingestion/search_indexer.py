"""Azure AI Search index schema management and atomic chunk upsert/deletion."""

from datetime import datetime, timezone
from typing import Any

from azure.core.credentials import AzureKeyCredential
from azure.core.exceptions import AzureError, ResourceNotFoundError
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    HnswAlgorithmConfiguration,
    SearchField,
    SearchFieldDataType,
    SearchIndex,
    SearchableField,
    SimpleField,
    VectorSearch,
    VectorSearchProfile,
)

from app.config.settings import AppSettings
from app.core.exceptions import ExternalServiceError
from app.models.domain import DocumentChunk
from app.utils.retry import execute_with_retry

_VECTOR_PROFILE_NAME = "hr-hnsw-profile"
_VECTOR_ALGO_NAME = "hr-hnsw-algo"


class SearchIndexer:
    """Manages Azure AI Search index lifecycle and chunk synchronization."""

    def __init__(self, settings: AppSettings) -> None:
        self._settings = settings
        self._index_client: SearchIndexClient | None = None
        self._search_client: SearchClient | None = None

    def _validate_config(self) -> tuple[str, AzureKeyCredential]:
        """Validate search endpoint/key configuration."""
        if not self._settings.AZURE_SEARCH_ENDPOINT or not self._settings.AZURE_SEARCH_API_KEY:
            raise ExternalServiceError(
                "Azure AI Search",
                "Endpoint or API key is not configured.",
            )
        return (
            self._settings.AZURE_SEARCH_ENDPOINT,
            AzureKeyCredential(self._settings.AZURE_SEARCH_API_KEY),
        )

    def _get_index_client(self) -> SearchIndexClient:
        """Lazily initialize SearchIndexClient."""
        if self._index_client is None:
            endpoint, credential = self._validate_config()
            self._index_client = SearchIndexClient(endpoint=endpoint, credential=credential)
        return self._index_client

    def _get_search_client(self) -> SearchClient:
        """Lazily initialize SearchClient."""
        if self._search_client is None:
            endpoint, credential = self._validate_config()
            self._search_client = SearchClient(
                endpoint=endpoint,
                index_name=self._settings.AZURE_SEARCH_INDEX_NAME,
                credential=credential,
            )
        return self._search_client

    def ensure_index_exists(self) -> None:
        """Create the HR policies hybrid search index if it does not yet exist."""
        index_client = self._get_index_client()
        index_name = self._settings.AZURE_SEARCH_INDEX_NAME
        try:
            index_client.get_index(index_name)
            return
        except ResourceNotFoundError:
            pass
        except AzureError as exc:
            raise ExternalServiceError("Azure AI Search", str(exc)) from exc

        fields = [
            SimpleField(
                name="chunk_id", type=SearchFieldDataType.String, key=True, filterable=True
            ),
            SimpleField(name="document_id", type=SearchFieldDataType.String, filterable=True),
            SearchableField(
                name="source_filename", type=SearchFieldDataType.String, filterable=True
            ),
            SimpleField(name="blob_path", type=SearchFieldDataType.String, filterable=True),
            SimpleField(name="policy_category", type=SearchFieldDataType.String, filterable=True),
            SearchableField(name="section_title", type=SearchFieldDataType.String),
            SimpleField(
                name="page_number",
                type=SearchFieldDataType.Int32,
                filterable=True,
                sortable=True,
            ),
            SimpleField(name="chunk_index", type=SearchFieldDataType.Int32, sortable=True),
            SimpleField(
                name="effective_date",
                type=SearchFieldDataType.String,
                filterable=True,
                sortable=True,
            ),
            SimpleField(name="content_hash", type=SearchFieldDataType.String, filterable=True),
            SimpleField(name="is_active", type=SearchFieldDataType.Boolean, filterable=True),
            SimpleField(
                name="access_roles",
                type=SearchFieldDataType.Collection(SearchFieldDataType.String),
                filterable=True,
            ),
            SearchableField(name="content", type=SearchFieldDataType.String),
            SearchField(
                name="content_vector",
                type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                searchable=True,
                hidden=True,
                vector_search_dimensions=self._settings.AZURE_OPENAI_EMBEDDING_DIMENSIONS,
                vector_search_profile_name=_VECTOR_PROFILE_NAME,
            ),
            SimpleField(
                name="ingested_at",
                type=SearchFieldDataType.DateTimeOffset,
                filterable=True,
                sortable=True,
            ),
        ]
        vector_search = VectorSearch(
            algorithms=[HnswAlgorithmConfiguration(name=_VECTOR_ALGO_NAME)],
            profiles=[
                VectorSearchProfile(
                    name=_VECTOR_PROFILE_NAME,
                    algorithm_configuration_name=_VECTOR_ALGO_NAME,
                )
            ],
        )
        index = SearchIndex(name=index_name, fields=fields, vector_search=vector_search)
        try:
            index_client.create_or_update_index(index)
        except AzureError as exc:
            raise ExternalServiceError("Azure AI Search", str(exc)) from exc

    def get_document_hash(self, document_id: str) -> str | None:
        """Return currently indexed SHA-256 content_hash for a document_id, if any."""
        client = self._get_search_client()
        safe_id = _escape_odata_literal(document_id)
        try:
            results = list(
                client.search(
                    search_text="*",
                    filter=f"document_id eq '{safe_id}'",
                    select=["content_hash"],
                    top=1,
                )
            )
            return str(results[0]["content_hash"]) if results else None
        except AzureError as exc:
            raise ExternalServiceError("Azure AI Search", str(exc)) from exc

    def delete_document_chunks(self, document_id: str) -> int:
        """Delete all indexed chunks belonging to document_id and return deleted count."""
        client = self._get_search_client()
        safe_id = _escape_odata_literal(document_id)
        try:
            hits = list(
                client.search(
                    search_text="*",
                    filter=f"document_id eq '{safe_id}'",
                    select=["chunk_id"],
                    top=1000,
                )
            )
            if not hits:
                return 0
            keys = [{"chunk_id": hit["chunk_id"]} for hit in hits]
            execute_with_retry(
                lambda: client.delete_documents(documents=keys),
                (AzureError,),
                f"search_delete:{document_id}",
            )
            return len(keys)
        except AzureError as exc:
            raise ExternalServiceError("Azure AI Search", str(exc)) from exc

    def upload_chunks(self, chunks: list[DocumentChunk]) -> int:
        """Upload embedded DocumentChunks in batches."""
        if not chunks:
            return 0
        client = self._get_search_client()
        now_iso = datetime.now(timezone.utc).isoformat()
        docs = [
            {
                "chunk_id": chunk.chunk_id,
                "document_id": chunk.meta.document_id,
                "source_filename": chunk.meta.source_filename,
                "blob_path": chunk.meta.blob_path,
                "policy_category": chunk.meta.policy_category,
                "section_title": chunk.section_title,
                "page_number": chunk.page_number,
                "chunk_index": chunk.chunk_index,
                "effective_date": chunk.meta.effective_date,
                "content_hash": chunk.meta.content_hash,
                "is_active": chunk.is_active,
                "access_roles": chunk.access_roles,
                "content": chunk.content,
                "content_vector": chunk.content_vector,
                "ingested_at": now_iso,
            }
            for chunk in chunks
        ]
        try:
            execute_with_retry(
                lambda: client.upload_documents(documents=docs),
                (AzureError,),
                "search_upload_chunks",
            )
        except AzureError as exc:
            raise ExternalServiceError("Azure AI Search", str(exc)) from exc
        return len(docs)

    def list_indexed_documents(self) -> list[dict[str, Any]]:
        """Aggregate indexed document summaries from active chunks."""
        client = self._get_search_client()
        try:
            hits = client.search(
                search_text="*",
                filter="is_active eq true",
                select=[
                    "document_id",
                    "source_filename",
                    "policy_category",
                    "effective_date",
                    "ingested_at",
                ],
                top=1000,
            )
            grouped: dict[str, dict[str, Any]] = {}
            for hit in hits:
                doc_id = str(hit["document_id"])
                if doc_id not in grouped:
                    grouped[doc_id] = {
                        "document_id": doc_id,
                        "source_filename": str(hit.get("source_filename", "")),
                        "policy_category": str(hit.get("policy_category", "general")),
                        "effective_date": str(hit.get("effective_date", "")),
                        "ingested_at": str(hit.get("ingested_at", "")),
                        "chunk_count": 0,
                    }
                grouped[doc_id]["chunk_count"] += 1
            return list(grouped.values())
        except AzureError as exc:
            raise ExternalServiceError("Azure AI Search", str(exc)) from exc


def _escape_odata_literal(value: str) -> str:
    """Escape single quotes in OData string literals."""
    return value.replace("'", "''")
