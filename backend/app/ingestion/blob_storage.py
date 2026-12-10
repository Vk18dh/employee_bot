"""Private Azure Blob Storage client wrapper for HR policy documents."""

from dataclasses import dataclass

from azure.core.exceptions import AzureError, ResourceNotFoundError
from azure.storage.blob import BlobServiceClient, ContainerClient

from app.config.settings import AppSettings
from app.core.exceptions import DocumentNotFoundError, ExternalServiceError
from app.utils.azure_auth import get_azure_credential
from app.utils.retry import execute_with_retry


@dataclass(frozen=True)
class BlobFileInfo:
    """Metadata descriptor for a stored HR policy blob."""

    blob_name: str
    size_bytes: int
    content_type: str
    metadata: dict[str, str]


class BlobStorageClient:
    """Reads, uploads, lists, and deletes blobs in a private Azure Blob container."""

    def __init__(self, settings: AppSettings) -> None:
        self._settings = settings
        self._container_name = settings.AZURE_STORAGE_CONTAINER_NAME
        self._container_client: ContainerClient | None = None

    def _get_container_client(self) -> ContainerClient:
        """Lazily initialize ContainerClient using connection string or Managed Identity."""
        if self._container_client is not None:
            return self._container_client

        use_conn_str = (
            not self._settings.AZURE_USE_MANAGED_IDENTITY
            and self._settings.AZURE_STORAGE_CONNECTION_STRING
        )
        if use_conn_str:
            service = BlobServiceClient.from_connection_string(
                self._settings.AZURE_STORAGE_CONNECTION_STRING
            )
        elif self._settings.AZURE_STORAGE_ACCOUNT_NAME:
            account_name = self._settings.AZURE_STORAGE_ACCOUNT_NAME
            account_url = f"https://{account_name}.blob.core.windows.net"
            service = BlobServiceClient(
                account_url=account_url,
                credential=get_azure_credential(),
            )
        else:
            raise ExternalServiceError(
                "Azure Blob Storage",
                "Neither connection string nor account name is configured.",
            )

        self._container_client = service.get_container_client(self._container_name)
        return self._container_client

    def list_blobs(self) -> list[BlobFileInfo]:
        """List all policy files in the configured private container."""
        container = self._get_container_client()
        try:
            blobs = execute_with_retry(
                lambda: list(container.list_blobs(include=["metadata"])),
                (AzureError,),
                "blob_list",
            )
        except AzureError as exc:
            raise ExternalServiceError("Azure Blob Storage", str(exc)) from exc

        return [
            BlobFileInfo(
                blob_name=blob.name,
                size_bytes=blob.size or 0,
                content_type=(blob.content_settings.content_type or "")
                if blob.content_settings
                else "",
                metadata=dict(blob.metadata or {}),
            )
            for blob in blobs
        ]

    def download_blob(self, blob_name: str) -> bytes:
        """Download raw bytes for a single policy blob."""
        client = self._get_container_client().get_blob_client(blob_name)
        try:
            return execute_with_retry(
                lambda: client.download_blob().readall(),
                (AzureError,),
                f"blob_download:{blob_name}",
            )
        except ResourceNotFoundError as exc:
            raise DocumentNotFoundError(blob_name) from exc
        except AzureError as exc:
            raise ExternalServiceError("Azure Blob Storage", str(exc)) from exc

    def upload_blob(
        self,
        blob_name: str,
        data: bytes,
        metadata: dict[str, str] | None = None,
    ) -> None:
        """Upload or overwrite a policy file in the private container."""
        client = self._get_container_client().get_blob_client(blob_name)
        try:
            execute_with_retry(
                lambda: client.upload_blob(data, overwrite=True, metadata=metadata or {}),
                (AzureError,),
                f"blob_upload:{blob_name}",
            )
        except AzureError as exc:
            raise ExternalServiceError("Azure Blob Storage", str(exc)) from exc

    def delete_blob(self, blob_name: str) -> bool:
        """Delete a blob if present; returns True if deleted, False if missing."""
        client = self._get_container_client().get_blob_client(blob_name)
        try:
            execute_with_retry(
                client.delete_blob,
                (AzureError,),
                f"blob_delete:{blob_name}",
            )
            return True
        except ResourceNotFoundError:
            return False
        except AzureError as exc:
            raise ExternalServiceError("Azure Blob Storage", str(exc)) from exc

    def check_health(self) -> bool:
        """Verify container existence without mutating data."""
        container = self._get_container_client()
        return bool(container.exists())
