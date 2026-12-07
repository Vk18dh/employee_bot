"""Unit tests for hybrid retrieval, context building, and RAG pipeline."""

from unittest.mock import MagicMock, patch

import pytest

from app.config.settings import AppSettings
from app.core.exceptions import ValidationAppError
from app.models.domain import RetrievedChunk, TokenUsage, UserContext
from app.prompts.system_prompts import INSUFFICIENT_EVIDENCE_RESPONSE
from app.rag.context_builder import ContextBuilder
from app.rag.pipeline import RAGPipeline, filter_used_citations, strip_inline_source_tags
from app.retrieval.search_retriever import SearchRetriever, _build_odata_filter
from app.utils.tokens import count_tokens


@pytest.mark.unit
def test_odata_filter_enforces_roles_and_rejects_injection() -> None:
    """OData filter includes active + role filter and rejects unallowlisted categories."""
    user = UserContext(user_id="u1", roles=["employee"])
    flt = _build_odata_filter(user, "leave")
    assert "is_active eq true" in flt
    assert "access_roles/any(r: search.in(r, 'employee', ','))" in flt
    assert "policy_category eq 'leave'" in flt

    with pytest.raises(ValidationAppError):
        _build_odata_filter(user, "leave' or 1 eq 1")


@pytest.mark.unit
def test_context_builder_enforces_token_budget() -> None:
    """ContextBuilder stops adding chunks once MAX_CONTEXT_TOKENS would be exceeded."""
    chunks = [
        RetrievedChunk(
            chunk_id=f"c{i}",
            document_id="doc",
            source_filename="Policy.pdf",
            section_title="Leave",
            page_number=i,
            effective_date="2026-01-01",
            content="Employees receive paid leave. " * 25,
            score=0.9 - i * 0.05,
        )
        for i in range(1, 6)
    ]
    builder = ContextBuilder(max_context_tokens=220)
    xml_text, included = builder.build(chunks)
    assert 1 <= len(included) < 5
    assert count_tokens(xml_text) <= 230
    assert "<retrieved_policies>" in xml_text


@pytest.mark.unit
def test_rag_pipeline_skips_llm_when_no_chunks_retrieved() -> None:
    """Zero retrieval hits must return insufficient_evidence without invoking LLM."""
    settings = AppSettings()
    retriever = MagicMock(spec=SearchRetriever)
    retriever.retrieve.return_value = []
    llm_client = MagicMock()

    pipeline = RAGPipeline(settings, retriever, llm_client)
    res = pipeline.run("What is the pet allowance?", UserContext("u1", ["employee"]))

    assert res.status == "insufficient_evidence"
    assert res.answer == INSUFFICIENT_EVIDENCE_RESPONSE
    llm_client.generate.assert_not_called()


@pytest.mark.unit
def test_rag_pipeline_generates_grounded_answer() -> None:
    """Qualifying chunks produce answered RAGResult with token accounting."""
    settings = AppSettings()
    chunk = RetrievedChunk(
        chunk_id="c1",
        document_id="leave",
        source_filename="Leave_and_Attendance_Policy_2026.pdf",
        section_title="Annual Leave",
        page_number=1,
        effective_date="2026-01-01",
        content="Full-time employees are entitled to 20 days of paid annual leave per year.",
        score=0.92,
    )
    retriever = MagicMock(spec=SearchRetriever)
    retriever.retrieve.return_value = [chunk]
    llm_client = MagicMock()
    llm_client.generate.return_value = (
        "Employees get 20 days of annual leave [Source: Leave_and_Attendance_Policy_2026.pdf, Page 1].",
        TokenUsage(prompt_tokens=200, completion_tokens=25, total_tokens=225),
    )

    pipeline = RAGPipeline(settings, retriever, llm_client)
    res = pipeline.run("How many annual leaves are available?", UserContext("u1", ["employee"]))

    assert res.status == "answered"
    assert "20 days" in res.answer
    assert res.token_usage.total_tokens == 225
    assert len(res.retrieved_chunks) == 1


@pytest.mark.unit
def test_search_retriever_filters_scores_and_maps_hits() -> None:
    """SearchRetriever drops hits below min_score and maps qualifying hits."""
    settings = AppSettings(
        AZURE_SEARCH_ENDPOINT="https://example.search.windows.net",
        AZURE_SEARCH_API_KEY="key",
        RETRIEVAL_MIN_SCORE_THRESHOLD=0.5,
    )
    embedder = MagicMock()
    embedder.embed_query.return_value = [0.1] * 1536
    retriever = SearchRetriever(settings, embedder)
    mock_client = MagicMock()
    mock_client.search.return_value = [
        {
            "chunk_id": "c1",
            "document_id": "leave",
            "source_filename": "Leave.pdf",
            "section_title": "Annual",
            "page_number": 1,
            "effective_date": "2026-01-01",
            "content": "20 days leave",
            "@search.score": 0.85,
        },
        {
            "chunk_id": "c2",
            "document_id": "leave",
            "source_filename": "Leave.pdf",
            "content": "weak match",
            "@search.score": 0.10,
        },
    ]
    with patch.object(retriever, "_get_client", return_value=mock_client):
        hits = retriever.retrieve("annual leave", UserContext("u1", ["employee"]))
    assert len(hits) == 1
    assert hits[0].chunk_id == "c1"
    assert hits[0].page_number == 1


@pytest.mark.unit
def test_filter_used_citations_excludes_unused_chunks_and_pages() -> None:
    """Only chunks and exact PDF pages cited in the answer should be returned."""
    chunks = [
        RetrievedChunk(
            chunk_id="c1",
            document_id="leave",
            source_filename="Leave_and_Attendance_Policy_2026.pdf",
            section_title="Annual Leave",
            page_number=1,
            effective_date="2026-01-01",
            content="20 days annual leave.",
            score=0.9,
        ),
        RetrievedChunk(
            chunk_id="c2",
            document_id="leave",
            source_filename="Leave_and_Attendance_Policy_2026.pdf",
            section_title="Late Arrival",
            page_number=2,
            effective_date="2026-01-01",
            content="Grace period until 9:45 AM.",
            score=0.88,
        ),
        RetrievedChunk(
            chunk_id="c3",
            document_id="holidays",
            source_filename="Official_Holidays_2026.txt",
            section_title="",
            page_number=None,
            effective_date="2026-01-01",
            content="10 official company holidays.",
            score=0.75,
        ),
    ]
    answer = (
        "Office start time has a 15-minute grace period until 9:45 AM "
        "[Source: Leave_and_Attendance_Policy_2026.pdf, Page 2]."
    )
    used = filter_used_citations(answer, chunks)
    assert len(used) == 1
    assert used[0].source_filename == "Leave_and_Attendance_Policy_2026.pdf"
    assert used[0].page_number == 2

    cleaned = strip_inline_source_tags(answer, chunks)
    assert "[Source:" not in cleaned
    assert cleaned == "Office start time has a 15-minute grace period until 9:45 AM."
