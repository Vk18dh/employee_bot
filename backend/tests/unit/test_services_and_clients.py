"""Unit tests for Azure client wrappers, retry utility, and application services."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from azure.core.credentials import AzureKeyCredential
from azure.core.exceptions import AzureError, ResourceNotFoundError
from azure.identity import DefaultAzureCredential
from openai import APIConnectionError
import pytest

from app.config.settings import AppSettings
from app.core.exceptions import DocumentNotFoundError, ExternalServiceError, IngestionError
from app.ingestion.blob_storage import BlobStorageClient
from app.ingestion.embedder import EmbeddingClient
from app.ingestion.search_indexer import SearchIndexer
from app.models.domain import DocumentChunk, DocumentMetadata, IngestionItemResult, TokenUsage
from app.rag.llm_client import LLMClient
from app.schemas.api_schemas import FeedbackRequest
from app.services.document_service import DocumentService
from app.services.feedback_service import FeedbackService
from app.services.health_service import HealthService
from app.utils.azure_auth import resolve_search_credential
from app.utils.openai_factory import create_azure_openai_client, normalize_azure_openai_endpoint
from app.utils.retry import execute_with_retry


@pytest.mark.unit
def test_execute_with_retry_recovers_after_transient_error() -> None:
    """Retry helper should succeed on retryable transient failures."""
    attempts = {"count": 0}

    def flaky() -> str:
        attempts["count"] += 1
        if attempts["count"] < 2:
            raise AzureError("transient")
        return "ok"

    assert execute_with_retry(flaky, (AzureError,), "flaky_op", max_attempts=3, base_delay_seconds=0.01) == "ok"
    assert attempts["count"] == 2


@pytest.mark.unit
def test_embedding_client_batches_and_validates_dimensions() -> None:
    """EmbeddingClient batches requests and validates vector dimension."""
    settings = AppSettings(
        AZURE_OPENAI_ENDPOINT="https://example.openai.azure.com/",
        AZURE_OPENAI_API_KEY="test-key",
        AZURE_OPENAI_EMBEDDING_DEPLOYMENT="embed-deploy",
        AZURE_OPENAI_EMBEDDING_DIMENSIONS=256,
    )
    client = EmbeddingClient(settings)
    mock_openai = MagicMock()
    expected_vec = [0.1] * 256
    mock_openai.embeddings.create.return_value = SimpleNamespace(
        data=[SimpleNamespace(index=0, embedding=expected_vec)]
    )

    with patch("app.ingestion.embedder.create_azure_openai_client", return_value=mock_openai):
        vec = client.embed_query("annual leave")
        assert vec == expected_vec

        mock_openai.embeddings.create.return_value = SimpleNamespace(
            data=[SimpleNamespace(index=0, embedding=[0.1, 0.2])]
        )
        with pytest.raises(ExternalServiceError):
            client.embed_query("bad dims")


@pytest.mark.unit
def test_llm_client_generate_and_error_translation() -> None:
    """LLMClient returns answer + TokenUsage and wraps SDK errors cleanly."""
    settings = AppSettings(
        AZURE_OPENAI_ENDPOINT="https://example.openai.azure.com/",
        AZURE_OPENAI_API_KEY="test-key",
        AZURE_OPENAI_CHAT_DEPLOYMENT="chat-deploy",
        AZURE_OPENAI_EMBEDDING_DEPLOYMENT="embed-deploy",
    )
    llm = LLMClient(settings)
    assert llm.check_configured()

    mock_openai = MagicMock()
    mock_openai.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="20 days [Leave.pdf]"))],
        usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15),
    )

    with patch("app.rag.llm_client.create_azure_openai_client", return_value=mock_openai):
        text, usage = llm.generate([{"role": "user", "content": "hi"}])
        assert "20 days" in text
        assert usage == TokenUsage(prompt_tokens=10, completion_tokens=5, total_tokens=15)

        mock_openai.chat.completions.create.side_effect = APIConnectionError(request=MagicMock())
        with pytest.raises(ExternalServiceError):
            llm.generate([{"role": "user", "content": "hi"}])


@pytest.mark.unit
def test_blob_client_operations_with_mock_container() -> None:
    """BlobStorageClient translates ResourceNotFoundError and lists blobs cleanly."""
    settings = AppSettings(AZURE_STORAGE_CONNECTION_STRING="UseDevelopmentStorage=true")
    blob_client = BlobStorageClient(settings)
    mock_container = MagicMock()
    mock_container.exists.return_value = True
    mock_container.list_blobs.return_value = [
        SimpleNamespace(
            name="policy.txt",
            size=100,
            content_settings=SimpleNamespace(content_type="text/plain"),
            metadata={"policy_category": "leave"},
        )
    ]
    mock_container.get_blob_client.return_value.delete_blob.side_effect = ResourceNotFoundError("missing")

    with patch.object(blob_client, "_get_container_client", return_value=mock_container):
        assert blob_client.check_health()
        listed = blob_client.list_blobs()
        assert len(listed) == 1
        assert listed[0].blob_name == "policy.txt"
        assert blob_client.delete_blob("missing.txt") is False


@pytest.mark.unit
def test_search_indexer_upload_and_delete() -> None:
    """SearchIndexer formats chunks cleanly and deletes matching document chunks."""
    settings = AppSettings(
        AZURE_SEARCH_ENDPOINT="https://example.search.windows.net",
        AZURE_SEARCH_API_KEY="search-key",
    )
    indexer = SearchIndexer(settings)
    mock_search = MagicMock()
    mock_search.search.return_value = [{"chunk_id": "doc_p1_c0"}]

    chunk = DocumentChunk(
        chunk_id="doc_p1_c0",
        meta=DocumentMetadata(
            document_id="doc",
            source_filename="doc.txt",
            blob_path="doc.txt",
            policy_category="general",
            effective_date="2026-01-01",
            content_hash="hash",
        ),
        section_title="",
        page_number=None,
        chunk_index=0,
        content="Policy text",
        content_vector=[0.1] * 1536,
    )

    with patch.object(indexer, "_get_search_client", return_value=mock_search):
        assert indexer.upload_chunks([chunk]) == 1
        assert indexer.delete_document_chunks("doc") == 1


@pytest.mark.unit
def test_document_health_and_feedback_services() -> None:
    """DocumentService, HealthService, and FeedbackService handle core workflows."""
    settings = AppSettings(_env_file=None)
    blob_client = MagicMock()
    indexer = MagicMock()
    ingestion_pipeline = MagicMock()
    doc_service = DocumentService(settings, blob_client, indexer, ingestion_pipeline)

    with pytest.raises(IngestionError):
        doc_service.upload_and_ingest("bad.exe", b"123")

    indexer.list_indexed_documents.return_value = []
    indexer.delete_document_chunks.return_value = 0
    with pytest.raises(DocumentNotFoundError):
        doc_service.delete_document("unknown-doc")

    retriever = MagicMock()
    llm_client = MagicMock()
    llm_client.check_configured.return_value = False
    health_svc = HealthService(settings, blob_client, retriever, llm_client)
    readiness = health_svc.get_readiness()
    assert readiness.status == "degraded"
    assert readiness.dependencies["blob_storage"] == "not_configured"

    fb_resp = FeedbackService().record_feedback(
        FeedbackRequest(request_id="req-100", rating="helpful")
    )
    assert fb_resp.status == "recorded"

    assert (
        normalize_azure_openai_endpoint("https://foundry-rag-2.openai.azure.com/openai/v1")
        == "https://foundry-rag-2.openai.azure.com/"
    )


@pytest.mark.unit
def test_managed_identity_and_key_credential_resolution() -> None:
    """OpenAI and AI Search clients support both API keys and Managed Identity RBAC."""
    rbac_settings = AppSettings(
        _env_file=None,
        AZURE_USE_MANAGED_IDENTITY=True,
        AZURE_SEARCH_ENDPOINT="https://example.search.windows.net",
        AZURE_SEARCH_API_KEY="stale-key-ignored",
        AZURE_OPENAI_ENDPOINT="https://example.openai.azure.com/",
        AZURE_OPENAI_API_KEY="stale-key-ignored",
    )
    assert isinstance(resolve_search_credential(rbac_settings), DefaultAzureCredential)

    key_settings = AppSettings(
        _env_file=None,
        AZURE_USE_MANAGED_IDENTITY=False,
        AZURE_SEARCH_ENDPOINT="https://example.search.windows.net",
        AZURE_SEARCH_API_KEY="active-key",
    )
    assert isinstance(resolve_search_credential(key_settings), AzureKeyCredential)

    fake_provider = MagicMock()
    with (
        patch("app.utils.openai_factory.get_openai_token_provider", return_value=fake_provider),
        patch("app.utils.openai_factory.AzureOpenAI") as mock_aoai,
    ):
        create_azure_openai_client(rbac_settings)
        mock_aoai.assert_called_once_with(
            azure_endpoint="https://example.openai.azure.com/",
            azure_ad_token_provider=fake_provider,
            api_version=rbac_settings.AZURE_OPENAI_API_VERSION,
            timeout=25.0,
        )


@pytest.mark.unit
def test_document_service_handles_event_grid_events() -> None:
    """Event Grid handler validates subscriptions, ingests new PDFs, and deletes removed ones."""
    settings = AppSettings(_env_file=None, AZURE_STORAGE_CONTAINER_NAME="hr-policies")
    blob_client = MagicMock()
    indexer = MagicMock()
    indexer.delete_document_chunks.return_value = 3
    ingestion_pipeline = MagicMock()
    ingestion_pipeline.ingest_from_blob.return_value = [
        IngestionItemResult(
            document_id="pet-care-pdf",
            source_filename="Pet_Care.pdf",
            status="indexed",
            chunks_indexed=4,
            content_hash="abc",
        )
    ]
    doc_service = DocumentService(settings, blob_client, indexer, ingestion_pipeline)

    handshake = doc_service.handle_event_grid_events(
        [
            {
                "eventType": "Microsoft.EventGrid.SubscriptionValidationEvent",
                "data": {"validationCode": "val-code-123"},
            }
        ]
    )
    assert handshake == {"validationResponse": "val-code-123"}

    summary = doc_service.handle_event_grid_events(
        [
            {
                "eventType": "Microsoft.Storage.BlobCreated",
                "subject": "/blobServices/default/containers/hr-policies/blobs/Pet_Care.pdf",
                "data": {},
            },
            {
                "eventType": "Microsoft.Storage.BlobCreated",
                "subject": "/blobServices/default/containers/hr-policies/blobs/logo.png",
                "data": {},
            },
            {
                "eventType": "Microsoft.Storage.BlobDeleted",
                "subject": "/blobServices/default/containers/hr-policies/blobs/Old_Policy.pdf",
                "data": {},
            },
        ]
    )
    assert summary == {"processed": 1, "skipped": 1, "deleted": 1, "failed": 0}
    ingestion_pipeline.ingest_from_blob.assert_called_once_with(
        blob_name="Pet_Care.pdf", force_reindex=False
    )
    indexer.delete_document_chunks.assert_called_once_with("old-policy-pdf")
