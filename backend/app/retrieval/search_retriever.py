"""Azure AI Search hybrid retrieval engine (BM25 + vector + OData RBAC filters)."""

from azure.core.credentials import AzureKeyCredential
from azure.core.exceptions import AzureError
from azure.search.documents import SearchClient
from azure.search.documents.models import VectorizedQuery

from app.config.settings import AppSettings
from app.core.exceptions import ExternalServiceError, ValidationAppError
from app.ingestion.embedder import EmbeddingClient
from app.models.domain import RetrievedChunk, UserContext
from app.utils.retry import execute_with_retry

_ALLOWED_CATEGORIES = frozenset(
    {"leave", "benefits", "remote_work", "holidays", "conduct", "general"}
)
_ALLOWED_ROLES = frozenset({"employee", "hr_admin"})


class SearchRetriever:
    """Executes hybrid keyword + vector retrieval against Azure AI Search."""

    def __init__(self, settings: AppSettings, embedder: EmbeddingClient) -> None:
        self._settings = settings
        self._embedder = embedder
        self._client: SearchClient | None = None

    def _get_client(self) -> SearchClient:
        """Lazily initialize SearchClient."""
        if self._client is None:
            if not self._settings.AZURE_SEARCH_ENDPOINT or not self._settings.AZURE_SEARCH_API_KEY:
                raise ExternalServiceError(
                    "Azure AI Search",
                    "Endpoint or API key is not configured.",
                )
            self._client = SearchClient(
                endpoint=self._settings.AZURE_SEARCH_ENDPOINT,
                index_name=self._settings.AZURE_SEARCH_INDEX_NAME,
                credential=AzureKeyCredential(self._settings.AZURE_SEARCH_API_KEY),
            )
        return self._client

    def retrieve(
        self,
        query: str,
        user_context: UserContext,
        policy_category: str | None = None,
        top_k: int | None = None,
    ) -> list[RetrievedChunk]:
        """Run hybrid search and return relevance-filtered RetrievedChunk records."""
        effective_top_k = top_k or self._settings.RETRIEVAL_TOP_K
        odata_filter = _build_odata_filter(user_context, policy_category)
        vector_query = VectorizedQuery(
            vector=self._embedder.embed_query(query),
            k_nearest_neighbors=max(effective_top_k * 2, 10),
            fields="content_vector",
        )
        raw_hits = self._execute_search(query, vector_query, odata_filter, effective_top_k)

        min_score = self._settings.RETRIEVAL_MIN_SCORE_THRESHOLD
        return [
            chunk
            for hit in raw_hits
            if (chunk := _hit_to_retrieved_chunk(hit, min_score)) is not None
        ]

    def _execute_search(
        self,
        query: str,
        vector_query: VectorizedQuery,
        odata_filter: str,
        top_k: int,
    ) -> list[dict[str, object]]:
        """Execute Azure AI Search hybrid query with bounded retries."""
        client = self._get_client()
        select_fields = [
            "chunk_id",
            "document_id",
            "source_filename",
            "section_title",
            "page_number",
            "effective_date",
            "content",
        ]
        try:
            return execute_with_retry(
                lambda: list(
                    client.search(
                        search_text=query,
                        vector_queries=[vector_query],
                        filter=odata_filter,
                        select=select_fields,
                        top=top_k,
                    )
                ),
                (AzureError,),
                "azure_search_hybrid_query",
            )
        except AzureError as exc:
            raise ExternalServiceError("Azure AI Search", str(exc)) from exc

    def check_health(self) -> bool:
        """Verify search index availability with a zero-cost document count check."""
        client = self._get_client()
        return client.get_document_count() >= 0


def _hit_to_retrieved_chunk(hit: dict[str, object], min_score: float) -> RetrievedChunk | None:
    """Convert raw Azure Search hit dict into RetrievedChunk if score passes threshold."""
    score = float(hit.get("@search.score") or 0.0)  # type: ignore[arg-type]
    if score < min_score:
        return None
    raw_page = hit.get("page_number")
    page_number = int(raw_page) if isinstance(raw_page, int) else None
    raw_rerank = hit.get("@search.reranker_score")
    reranker_score = float(raw_rerank) if isinstance(raw_rerank, (int, float)) else None
    return RetrievedChunk(
        chunk_id=str(hit["chunk_id"]),
        document_id=str(hit["document_id"]),
        source_filename=str(hit.get("source_filename", "")),
        section_title=str(hit.get("section_title", "")),
        page_number=page_number,
        effective_date=str(hit.get("effective_date", "")),
        content=str(hit.get("content", "")),
        score=score,
        reranker_score=reranker_score,
    )


def _build_odata_filter(user_context: UserContext, policy_category: str | None) -> str:
    """Build allowlisted OData security and metadata filter expression."""
    clauses = ["is_active eq true"]

    safe_roles = [role for role in user_context.roles if role in _ALLOWED_ROLES]
    if not safe_roles:
        safe_roles = ["employee"]
    role_csv = ",".join(safe_roles)
    clauses.append(f"access_roles/any(r: search.in(r, '{role_csv}', ','))")

    if policy_category is not None:
        if policy_category not in _ALLOWED_CATEGORIES:
            raise ValidationAppError(f"Unsupported policy_category filter '{policy_category}'.")
        clauses.append(f"policy_category eq '{policy_category}'")

    return " and ".join(clauses)
