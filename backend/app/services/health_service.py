"""Application liveness and Azure dependency readiness service."""

from datetime import datetime, timezone

from azure.core.exceptions import AzureError

from app.config.settings import AppSettings
from app.core.exceptions import ExternalServiceError
from app.ingestion.blob_storage import BlobStorageClient
from app.rag.llm_client import LLMClient
from app.retrieval.search_retriever import SearchRetriever
from app.schemas.api_schemas import HealthResponse, ReadinessResponse


class HealthService:
    """Evaluates service liveness and downstream Azure connectivity."""

    def __init__(
        self,
        settings: AppSettings,
        blob_client: BlobStorageClient,
        retriever: SearchRetriever,
        llm_client: LLMClient,
    ) -> None:
        self._settings = settings
        self._blob_client = blob_client
        self._retriever = retriever
        self._llm_client = llm_client

    def get_liveness(self) -> HealthResponse:
        """Return basic process health metadata."""
        return HealthResponse(
            status="ok",
            app_name=self._settings.APP_NAME,
            version=self._settings.APP_VERSION,
            environment=self._settings.APP_ENV,
        )

    def get_readiness(self) -> ReadinessResponse:
        """Check downstream Azure Blob, AI Search, and Azure OpenAI readiness."""
        dependencies: dict[str, str] = {}

        dependencies["blob_storage"] = self._check_blob()
        dependencies["azure_ai_search"] = self._check_search()
        dependencies["azure_openai"] = (
            "ok" if self._llm_client.check_configured() else "not_configured"
        )
        if self._settings.has_unresolved_keyvault_refs():
            dependencies["key_vault_refs"] = "unresolved"

        is_ready = all(val == "ok" for val in dependencies.values())
        return ReadinessResponse(
            status="ready" if is_ready else "degraded",
            dependencies=dependencies,
            timestamp=datetime.now(timezone.utc),
        )

    def _check_blob(self) -> str:
        """Check Blob Storage container accessibility safely."""
        if not self._settings.is_blob_configured():
            return "not_configured"
        try:
            return "ok" if self._blob_client.check_health() else "missing_container"
        except (AzureError, ExternalServiceError):
            return "unreachable"

    def _check_search(self) -> str:
        """Check Azure AI Search index accessibility safely."""
        if not self._settings.is_search_configured():
            return "not_configured"
        try:
            return "ok" if self._retriever.check_health() else "unreachable"
        except (AzureError, ExternalServiceError):
            return "unreachable"
