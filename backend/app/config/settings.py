"""Application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_ROOT_ENV_FILE = str(Path(__file__).resolve().parents[3] / ".env")


class AppSettings(BaseSettings):
    """Centralized validated configuration for the Employee Policy AI Assistant."""

    model_config = SettingsConfigDict(
        env_file=(_ROOT_ENV_FILE, ".env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # Application settings
    APP_NAME: str = "Employee Policy AI Assistant"
    APP_ENV: Literal["development", "staging", "production", "test"] = "development"
    APP_VERSION: str = "0.1.0"
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    API_PREFIX: str = "/api/v1"
    ALLOWED_ORIGINS: str = "http://localhost:8000,http://127.0.0.1:8000"

    # Azure Blob Storage
    AZURE_STORAGE_CONNECTION_STRING: str = ""
    AZURE_STORAGE_ACCOUNT_NAME: str = ""
    AZURE_STORAGE_CONTAINER_NAME: str = "hr-policies"

    # Azure AI Search
    AZURE_SEARCH_ENDPOINT: str = ""
    AZURE_SEARCH_API_KEY: str = ""
    AZURE_SEARCH_INDEX_NAME: str = "hr-policies-index"
    AZURE_SEARCH_API_VERSION: str = "2024-07-01"

    # Azure OpenAI / Microsoft Foundry
    AZURE_OPENAI_ENDPOINT: str = ""
    AZURE_OPENAI_API_KEY: str = ""
    AZURE_OPENAI_API_VERSION: str = "2024-10-21"
    AZURE_OPENAI_CHAT_DEPLOYMENT: str = ""
    AZURE_OPENAI_EMBEDDING_DEPLOYMENT: str = ""
    AZURE_OPENAI_EMBEDDING_DIMENSIONS: int = Field(default=1536, ge=256, le=3072)

    # RAG & Ingestion tuning
    CHUNK_SIZE_TOKENS: int = Field(default=500, ge=100, le=2000)
    CHUNK_OVERLAP_TOKENS: int = Field(default=75, ge=0, le=500)
    RETRIEVAL_TOP_K: int = Field(default=5, ge=1, le=20)
    RETRIEVAL_MIN_SCORE_THRESHOLD: float = Field(default=0.015, ge=0.0, le=1.0)
    LLM_TEMPERATURE: float = Field(default=0.0, ge=0.0, le=1.0)
    LLM_MAX_TOKENS: int = Field(default=800, ge=100, le=4096)
    MAX_QUERY_LENGTH: int = Field(default=1000, ge=20, le=4000)
    MAX_CONTEXT_TOKENS: int = Field(default=3500, ge=500, le=16000)
    MAX_UPLOAD_FILE_BYTES: int = Field(default=20 * 1024 * 1024, ge=1024)

    # Security & Authentication
    AZURE_USE_MANAGED_IDENTITY: bool = False
    AUTH_ENABLED: bool = False
    HR_ADMIN_API_KEY: str = ""
    EVENT_GRID_WEBHOOK_TOKEN: str = ""
    ENTRA_TENANT_ID: str = ""
    ENTRA_CLIENT_ID: str = ""
    ENTRA_AUDIENCE: str = ""

    # Observability
    APPLICATIONINSIGHTS_CONNECTION_STRING: str = ""

    @field_validator("CHUNK_OVERLAP_TOKENS")
    @classmethod
    def validate_overlap_smaller_than_chunk(cls, value: int, info: object) -> int:
        """Ensure chunk overlap is strictly smaller than chunk size."""
        data = getattr(info, "data", {})
        chunk_size = data.get("CHUNK_SIZE_TOKENS", 500)
        if value >= chunk_size:
            raise ValueError("CHUNK_OVERLAP_TOKENS must be smaller than CHUNK_SIZE_TOKENS.")
        return value

    @property
    def cors_origins(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.ALLOWED_ORIGINS.split(",") if origin.strip()]

    def is_blob_configured(self) -> bool:
        """Return True if Azure Blob connection string or account name (for RBAC) is set."""
        if self.AZURE_USE_MANAGED_IDENTITY:
            return bool(self.AZURE_STORAGE_ACCOUNT_NAME)
        return bool(self.AZURE_STORAGE_CONNECTION_STRING or self.AZURE_STORAGE_ACCOUNT_NAME)

    def is_search_configured(self) -> bool:
        """Return True if Azure AI Search endpoint is set (key or Managed Identity RBAC)."""
        return bool(self.AZURE_SEARCH_ENDPOINT)

    def is_openai_configured(self) -> bool:
        """Return True if Azure OpenAI endpoint and deployments are set (key or RBAC)."""
        return bool(
            self.AZURE_OPENAI_ENDPOINT
            and self.AZURE_OPENAI_CHAT_DEPLOYMENT
            and self.AZURE_OPENAI_EMBEDDING_DEPLOYMENT
        )

    def has_unresolved_keyvault_refs(self) -> bool:
        """Return True if any Azure Key Vault reference failed to resolve at runtime."""
        secret_fields = (
            self.AZURE_STORAGE_CONNECTION_STRING,
            self.AZURE_SEARCH_API_KEY,
            self.AZURE_OPENAI_API_KEY,
            self.HR_ADMIN_API_KEY,
            self.EVENT_GRID_WEBHOOK_TOKEN,
            self.APPLICATIONINSIGHTS_CONNECTION_STRING,
        )
        return any(is_unresolved_keyvault_ref(value) for value in secret_fields)


def is_unresolved_keyvault_ref(value: str) -> bool:
    """Return True if an environment value still contains a raw @Microsoft.KeyVault(...) tag."""
    return value.strip().startswith("@Microsoft.KeyVault(")


@lru_cache(maxsize=1)
def get_settings() -> AppSettings:
    """Return cached application settings instance."""
    return AppSettings()
