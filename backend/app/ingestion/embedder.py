"""Azure OpenAI embedding generation client with batching and retry support."""

from openai import APIConnectionError, APIError, APITimeoutError, AzureOpenAI, RateLimitError

from app.config.settings import AppSettings
from app.core.exceptions import ExternalServiceError
from app.utils.openai_factory import create_azure_openai_client
from app.utils.retry import execute_with_retry

_RETRYABLE_OPENAI_ERRORS = (RateLimitError, APITimeoutError, APIConnectionError)


class EmbeddingClient:
    """Generates vector embeddings via Azure OpenAI for ingestion and retrieval."""

    def __init__(self, settings: AppSettings) -> None:
        self._settings = settings
        self._client: AzureOpenAI | None = None

    def _get_client(self) -> AzureOpenAI:
        """Lazily initialize AzureOpenAI client."""
        if self._client is None:
            self._client = create_azure_openai_client(self._settings, timeout=20.0)
        return self._client

    def embed_texts(self, texts: list[str], batch_size: int = 16) -> list[list[float]]:
        """Generate embedding vectors for a list of strings in bounded batches."""
        if not texts:
            return []
        if not self._settings.AZURE_OPENAI_EMBEDDING_DEPLOYMENT:
            raise ExternalServiceError(
                "Azure OpenAI",
                "Embedding deployment name is not configured.",
            )

        client = self._get_client()
        vectors: list[list[float]] = []

        for start in range(0, len(texts), batch_size):
            batch = texts[start : start + batch_size]
            try:
                response = execute_with_retry(
                    lambda b=batch: client.embeddings.create(
                        model=self._settings.AZURE_OPENAI_EMBEDDING_DEPLOYMENT,
                        input=b,
                    ),
                    _RETRYABLE_OPENAI_ERRORS,
                    "azure_openai_embeddings",
                )
            except APIError as exc:
                raise ExternalServiceError("Azure OpenAI Embeddings", str(exc)) from exc

            for item in sorted(response.data, key=lambda entry: entry.index):
                vector = list(item.embedding)
                if len(vector) != self._settings.AZURE_OPENAI_EMBEDDING_DIMENSIONS:
                    raise ExternalServiceError(
                        "Azure OpenAI Embeddings",
                        f"Expected {self._settings.AZURE_OPENAI_EMBEDDING_DIMENSIONS} dims, "
                        f"got {len(vector)}.",
                    )
                vectors.append(vector)

        return vectors

    def embed_query(self, query: str) -> list[float]:
        """Generate a single embedding vector for an employee search query."""
        return self.embed_texts([query], batch_size=1)[0]
