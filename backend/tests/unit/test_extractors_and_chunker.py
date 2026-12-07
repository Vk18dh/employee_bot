"""Unit tests for document extraction, chunking, and ingestion pipeline."""

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app.config.settings import AppSettings
from app.core.exceptions import IngestionError
from app.ingestion.chunker import TextChunker
from app.ingestion.extractors import extract_segments
from app.ingestion.pipeline import IngestionPipeline
from app.models.domain import DocumentMetadata
from app.utils.tokens import count_tokens

SAMPLE_DIR = Path(__file__).resolve().parents[3] / "sample_documents"


@pytest.mark.unit
def test_extract_sample_documents_formats() -> None:
    """All three synthetic sample documents (PDF, DOCX, TXT) must extract cleanly."""
    pdf_path = SAMPLE_DIR / "Leave_and_Attendance_Policy_2026.pdf"
    docx_path = SAMPLE_DIR / "Remote_Work_and_Benefits_Handbook.docx"
    txt_path = SAMPLE_DIR / "Official_Holidays_2026.txt"

    pdf_segments = extract_segments(pdf_path.name, pdf_path.read_bytes())
    assert len(pdf_segments) == 2
    assert [seg.page_number for seg in pdf_segments] == [1, 2]
    assert "20 days of paid annual leave" in pdf_segments[0].text

    docx_segments = extract_segments(docx_path.name, docx_path.read_bytes())
    assert len(docx_segments) >= 3
    assert any("60 calendar days" in seg.text for seg in docx_segments)

    txt_segments = extract_segments(txt_path.name, txt_path.read_bytes())
    assert len(txt_segments) == 1
    assert "10 official company holidays" in txt_segments[0].text


@pytest.mark.unit
def test_extract_rejects_unsupported_and_empty_inputs() -> None:
    """Unsupported extensions and empty bytes must raise IngestionError."""
    with pytest.raises(IngestionError):
        extract_segments("image.png", b"123")
    with pytest.raises(IngestionError):
        extract_segments("empty.txt", b"")


@pytest.mark.unit
def test_chunker_respects_token_limits_and_page_metadata() -> None:
    """Chunks must stay bounded near chunk_size_tokens and retain page attribution."""
    pdf_path = SAMPLE_DIR / "Leave_and_Attendance_Policy_2026.pdf"
    segments = extract_segments(pdf_path.name, pdf_path.read_bytes())
    chunker = TextChunker(chunk_size_tokens=120, overlap_tokens=20)
    meta = DocumentMetadata(
        document_id="leave-policy",
        source_filename=pdf_path.name,
        blob_path=pdf_path.name,
        policy_category="leave",
        effective_date="2026-01-01",
        content_hash="abc123",
    )
    chunks = chunker.chunk_segments(segments, meta)
    assert len(chunks) >= 2
    assert all(count_tokens(chunk.content) <= 135 for chunk in chunks)
    assert all(chunk.page_number in (1, 2) for chunk in chunks)


@pytest.mark.unit
def test_ingestion_pipeline_idempotency_and_reindexing() -> None:
    """Unchanged content hash skips re-embedding; changed hash deletes old chunks first."""
    settings = AppSettings()
    blob_client = MagicMock()
    embedder = MagicMock()
    embedder.embed_texts.side_effect = lambda texts: [[0.1] * 1536 for _ in texts]
    indexer = MagicMock()
    indexer.get_document_hash.return_value = None
    indexer.delete_document_chunks.return_value = 2
    indexer.upload_chunks.side_effect = len

    pipeline = IngestionPipeline(settings, blob_client, embedder, indexer)
    first = pipeline.ingest_bytes("holiday.txt", b"Jan 1 New Year", policy_category="holidays")
    assert first.status == "indexed"
    assert first.chunks_indexed == 1
    assert first.chunks_deleted == 2

    # Second run with matching hash must skip embedding/indexing
    indexer.get_document_hash.return_value = first.content_hash
    second = pipeline.ingest_bytes("holiday.txt", b"Jan 1 New Year", policy_category="holidays")
    assert second.status == "skipped"
    assert embedder.embed_texts.call_count == 1
