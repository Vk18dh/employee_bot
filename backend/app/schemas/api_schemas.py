"""External HTTP request and response Pydantic schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

PolicyCategory = Literal["leave", "benefits", "remote_work", "holidays", "conduct", "general"]
ChatStatus = Literal[
    "answered",
    "insufficient_evidence",
    "blocked_input",
    "out_of_scope",
    "policy_conflict",
]


class HealthResponse(BaseModel):
    """Liveness endpoint response schema."""

    status: str
    app_name: str
    version: str
    environment: str


class ReadinessResponse(BaseModel):
    """Readiness endpoint response schema."""

    status: Literal["ready", "degraded"]
    dependencies: dict[str, str]
    timestamp: datetime


class ChatHistoryTurn(BaseModel):
    """Single historical user or assistant turn supplied by browser state."""

    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=2000)


class ChatRequest(BaseModel):
    """Request body for POST /api/v1/chat."""

    question: str = Field(..., min_length=1, max_length=2000)
    conversation_history: list[ChatHistoryTurn] = Field(default_factory=list, max_length=6)
    policy_category: PolicyCategory | None = None


class CitationSchema(BaseModel):
    """Source citation metadata attached to a grounded policy answer."""

    document_id: str
    source_filename: str
    page_number: int | None = None
    section_title: str = ""
    excerpt: str
    relevance_score: float


class TokenUsageSchema(BaseModel):
    """Token consumption breakdown for a chat turn."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class ChatMetadataSchema(BaseModel):
    """Timing and token metrics returned in ChatResponse."""

    retrieval_latency_ms: int = 0
    llm_latency_ms: int = 0
    total_latency_ms: int = 0
    token_usage: TokenUsageSchema = Field(default_factory=TokenUsageSchema)


class ChatResponse(BaseModel):
    """Response body for POST /api/v1/chat."""

    request_id: str
    status: ChatStatus
    answer: str
    citations: list[CitationSchema] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    metadata: ChatMetadataSchema = Field(default_factory=ChatMetadataSchema)


class DocumentSummarySchema(BaseModel):
    """Indexed document summary returned by GET /api/v1/documents."""

    document_id: str
    source_filename: str
    policy_category: str = "general"
    chunk_count: int = 0
    effective_date: str = ""
    ingested_at: str = ""


class DocumentListResponse(BaseModel):
    """Response body for GET /api/v1/documents."""

    documents: list[DocumentSummarySchema]
    total: int


class UploadDocumentResponse(BaseModel):
    """Response body for POST /api/v1/documents/upload."""

    document_id: str
    source_filename: str
    status: str
    chunks_indexed: int
    chunks_deleted: int
    content_hash: str


class IngestTriggerRequest(BaseModel):
    """Request body for POST /api/v1/documents/ingest."""

    blob_name: str | None = None
    force_reindex: bool = False


class IngestBatchResponse(BaseModel):
    """Response body for POST /api/v1/documents/ingest."""

    processed: int
    skipped: int
    failed: int
    results: list[dict[str, str | int]]


class DeleteDocumentResponse(BaseModel):
    """Response body for DELETE /api/v1/documents/{document_id}."""

    document_id: str
    status: str
    chunks_removed: int
    blob_deleted: bool


class FeedbackRequest(BaseModel):
    """Request body for POST /api/v1/feedback."""

    request_id: str = Field(..., min_length=4, max_length=128)
    rating: Literal["helpful", "not_helpful"]
    category: str | None = Field(default=None, max_length=64)
    comment: str | None = Field(default=None, max_length=500)


class FeedbackResponse(BaseModel):
    """Response body for POST /api/v1/feedback."""

    status: str
    request_id: str


class AuthConfigResponse(BaseModel):
    """Public Microsoft Entra ID configuration for browser SPA sign-in."""

    auth_enabled: bool
    tenant_id: str = ""
    client_id: str = ""
    audience: str = ""
    scope: str = ""


class AuthUserResponse(BaseModel):
    """Resolved caller identity and RBAC role flags."""

    user_id: str
    roles: list[str]
    is_hr_admin: bool
    is_authenticated: bool
