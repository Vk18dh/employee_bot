"""Internal domain entities shared across RAG, retrieval, ingestion, and guardrails."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class UserContext:
    """Authenticated or MVP principal context for authorization-aware retrieval."""

    user_id: str
    roles: list[str]
    is_authenticated: bool = False


@dataclass(frozen=True)
class ExtractedSegment:
    """Normalized text extracted from one PDF page or DOCX/TXT section."""

    text: str
    page_number: int | None = None
    section_title: str = ""


@dataclass(frozen=True)
class DocumentMetadata:
    """Normalized document-level metadata shared across all generated chunks."""

    document_id: str
    source_filename: str
    blob_path: str
    policy_category: str
    effective_date: str
    content_hash: str


@dataclass
class DocumentChunk:
    """Index-ready chunk with metadata and optional vector embedding."""

    chunk_id: str
    meta: DocumentMetadata
    section_title: str
    page_number: int | None
    chunk_index: int
    content: str
    is_active: bool = True
    access_roles: list[str] = field(default_factory=lambda: ["employee", "hr_admin"])
    content_vector: list[float] = field(default_factory=list)


@dataclass(frozen=True)
class RetrievedChunk:
    """Search hit returned by Azure AI Search hybrid retrieval."""

    chunk_id: str
    document_id: str
    source_filename: str
    section_title: str
    page_number: int | None
    effective_date: str
    content: str
    score: float
    reranker_score: float | None = None


@dataclass(frozen=True)
class TokenUsage:
    """LLM token consumption counts."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


@dataclass
class GuardrailDecision:
    """Outcome from input or output guardrail evaluation."""

    allowed: bool
    status: str = "ok"
    reason: str = ""
    warnings: list[str] = field(default_factory=list)
    sanitized_text: str = ""


@dataclass
class RAGResult:
    """Output produced by RAGPipeline prior to API schema serialization."""

    status: str
    answer: str
    retrieved_chunks: list[RetrievedChunk] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    token_usage: TokenUsage = field(default_factory=TokenUsage)
    retrieval_latency_ms: int = 0
    llm_latency_ms: int = 0


@dataclass
class IngestionItemResult:
    """Per-document ingestion outcome."""

    document_id: str
    source_filename: str
    status: str
    chunks_indexed: int = 0
    chunks_deleted: int = 0
    content_hash: str = ""
    error_message: str = ""
