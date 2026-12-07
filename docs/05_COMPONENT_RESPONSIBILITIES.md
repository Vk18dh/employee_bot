# 05. Component Responsibilities

This document defines the strict single-responsibility boundaries, inputs, outputs, and collaborators for each architectural layer in the Employee Policy AI Assistant.

---

## 1. API Layer (`backend/app/api/`)

### 1.1 Responsibilities
- Expose versioned REST endpoints (`/api/v1/health`, `/api/v1/chat`, `/api/v1/documents`, `/api/v1/feedback`).
- Deserialize and validate HTTP request bodies, query parameters, and multipart file uploads via Pydantic `schemas/`.
- Inject configured service instances and `UserContext` via `api/dependencies.py`.
- Enforce route-level authorization dependencies (e.g., `require_hr_admin` for document ingestion/deletion).
- Return standardized JSON responses and HTTP status codes (`200`, `201`, `400`, `401`, `403`, `404`, `422`, `502`, `503`).

### 1.2 Explicit Non-Responsibilities
- Never instantiates Azure SDK clients per request without lifecycle management.
- Never performs text chunking, prompt formatting, or direct Azure Search queries.
- Never swallows exceptions silently; lets `core/exceptions.py` handlers format uniform `ErrorResponse` payloads.

---

## 2. Service Layer (`backend/app/services/`)

### 2.1 `ChatService`
- Receives validated `ChatRequest` and `UserContext`.
- Generates or propagates `request_id` for end-to-end log correlation.
- Invokes `InputGuardrail` -> `RAGPipeline` -> `OutputGuardrail` in sequence.
- Records stage timings (`retrieval_latency_ms`, `llm_latency_ms`, `total_latency_ms`) and token usage.
- Maps internal `RAGResult` and `GuardrailDecision` into `ChatResponse` (including `status`: `answered | insufficient_evidence | blocked_input | policy_conflict`).

### 2.2 `DocumentService`
- Coordinates HR Admin operations: uploading new/updated policy files to Azure Blob Storage, invoking `IngestionPipeline`, listing indexed/stored documents, and deleting stale documents from both Blob Storage and Azure AI Search.
- Enforces allowed file extensions (`.pdf`, `.docx`, `.txt`) and size limits before touching Blob Storage.

### 2.3 `HealthService`
- Executes lightweight liveness checks (process alive) and readiness probes (verifying configuration completeness and optional non-destructive connectivity checks to Blob Storage, Azure AI Search, and Azure OpenAI).

### 2.4 `FeedbackService`
- Validates `FeedbackRequest` (`request_id`, `rating`, optional `comment`, `category`) and emits structured audit log events (and future Application Insights custom events) without requiring an MVP database.

---

## 3. Guardrail Layer (`backend/app/guardrails/`)

The guardrail layer is an **independent enforcement boundary**—it does not depend on `RAGPipeline` internals and can be unit-tested and updated independently of prompt wording.

### 3.1 `InputGuardrail`
- **Empty / Whitespace Check:** Rejects blank or punctuation-only queries before calling Azure OpenAI embeddings (saves cost and latency).
- **Length & Character Sanitization:** Enforces `MAX_QUERY_LENGTH` (default 1000 chars) and strips control characters.
- **Prompt Injection Detection:** Detects common jailbreak/override patterns (e.g., *"ignore previous instructions"*, *"reveal system prompt"*, *"act as unrestricted AI"*, delimiter spoofing) and blocks or flags them cleanly.
- **Domain Relevance Screening:** Evaluates whether queries are clearly non-HR (e.g., general coding tasks, unrelated trivia) using lightweight deterministic/heuristic rules plus optional low-cost classification if configured, returning a polite scope boundary message.

### 3.2 `OutputGuardrail`
- **Context Grounding & Refusal Enforcement:** Ensures that when retrieval returns zero chunks above `RETRIEVAL_MIN_SCORE_THRESHOLD`, the system never calls or trusts an ungrounded LLM guess and returns the canonical insufficient-information response.
- **Citation Verification:** Validates that substantive policy answers map back to at least one retrieved `chunk_id` / `source_filename`.
- **Conflicting-Policy Detection:** Inspects retrieved chunks from different documents or effective dates for contradictory numeric values or mutually exclusive rules (e.g., conflicting notice periods across two policy versions) and attaches a structured conflict warning prompting HR verification.
- **System-Prompt Leakage Check:** Ensures response text does not echo internal prompt delimiters or sensitive configuration markers.

---

## 4. Retrieval Layer (`backend/app/retrieval/`)

### 4.1 Responsibilities
- Compute query vector embeddings via the configured Azure OpenAI embedding deployment.
- Execute **Hybrid Search** against Azure AI Search combining:
  - Full-text BM25 keyword query (`search_text`).
  - Dense vector query (`VectorizedQuery` with `k_nearest_neighbors`).
  - OData metadata filters (`is_active eq true`, optional `policy_category`, and future `access_roles/any(...)` for Entra ID RBAC).
- Apply `RETRIEVAL_TOP_K` and `RETRIEVAL_MIN_SCORE_THRESHOLD` filtering to discard weak matches.
- Normalize Azure Search hit records into `RetrievedChunk` domain models containing `chunk_id`, `content`, `source_filename`, `page_number`, `section_title`, `effective_date`, and `score`.

---

## 5. RAG Layer (`backend/app/rag/`)

### 5.1 `ContextBuilder`
- Deduplicates overlapping chunks from the same document/page when adjacent.
- Packs top-ranked `RetrievedChunk` items into a structured context block labeled with `[Source: <filename> | Page: <n>]` while staying strictly within `MAX_CONTEXT_TOKENS` (using `tiktoken`).

### 5.2 `LLMClient`
- Wraps `openai.AzureOpenAI` chat completions with `temperature=0.0` (deterministic policy extraction), bounded `max_tokens`, configurable timeouts, and explicit retry/error translation into `ExternalServiceError`.

### 5.3 `RAGPipeline`
- Orchestrates: `Retriever.search()` -> early exit if no qualifying chunks -> `ContextBuilder.build()` -> prompt assembly from `prompts/` -> `LLMClient.generate()` -> `CitationMapper` -> returns `RAGResult`.

---

## 6. Ingestion Layer (`backend/app/ingestion/`)

### 6.1 Responsibilities
- **`BlobStorageClient`:** Uploads, downloads, lists, and deletes blobs in the private Azure Blob Storage container.
- **`DocumentExtractor`:** Dispatches by MIME/extension (`.pdf` via `pypdf` preserving per-page boundaries, `.docx` via `python-docx` preserving paragraph/heading structure, `.txt` UTF-8 decoding).
- **`TextChunker`:** Splits extracted text into token-bounded chunks (`CHUNK_SIZE_TOKENS = 500`, `CHUNK_OVERLAP_TOKENS = 75`) while preserving `page_number` and nearest heading metadata.
- **`MetadataExtractor`:** Computes SHA-256 `content_hash`, extracts normalized filename, `document_id`, `policy_category`, and ingestion timestamp.
- **`EmbeddingClient`:** Batches chunk texts to the Azure OpenAI embedding deployment with rate-limit-aware batch sizes.
- **`SearchIndexer`:** Creates/validates the Azure AI Search index schema, deletes existing chunks for a replaced `document_id` (preventing stale policy fragments), and uploads new chunk documents in batches.

---

## 7. Prompts Layer (`backend/app/prompts/`)

### 7.1 Responsibilities
- Store immutable, version-tagged prompt templates (`SYSTEM_PROMPT_V1`, `CONTEXT_WRAPPER_TEMPLATE`, `INSUFFICIENT_EVIDENCE_RESPONSE`, `OFF_TOPIC_RESPONSE`, `CONFLICT_NOTICE_TEMPLATE`).
- Isolate prompt engineering edits from Python control flow so prompts can be reviewed, diffed, and regression-tested cleanly.

---

## 8. Configuration & Core Layer (`backend/app/config/`, `backend/app/core/`)

### 8.1 Configuration (`config/settings.py`)
- Single source of truth for environment variables using `pydantic_settings.BaseSettings`.
- Validates required Azure endpoints, keys, deployment names, and numeric bounds on startup (fail-fast on misconfiguration).

### 8.2 Core (`core/`)
- **`exceptions.py`:** Typed exception hierarchy (`AppError`, `ValidationError`, `GuardrailViolationError`, `AuthenticationError`, `AuthorizationError`, `DocumentNotFoundError`, `ExternalServiceError`).
- **`logging.py`:** Structured JSON/key-value logger that redacts secrets and injects `request_id`.
- **`security.py`:** `UserContext` model, MVP `X-Admin-API-Key` verifier, and extensible `AuthProvider` interface for future Microsoft Entra ID JWT validation.
- **`telemetry.py`:** Lightweight latency/token metrics collector structured for future OpenTelemetry -> Azure Application Insights export.

---

## 9. Frontend Components (`frontend/`)

### 9.1 Responsibilities
- **`index.html`:** Accessible chat UI shell with suggested HR questions, conversation feed, input bar, and clear disclaimer.
- **`apiClient.js`:** Communicates with `/api/v1/chat`, `/api/v1/feedback`, and `/api/v1/health`.
- **`stateManager.js`:** Holds `sessionStorage` chat turns (capped to last N turns) and manages `isLoading` state to prevent duplicate submissions.
- **`uiRenderer.js`:** Safely renders assistant replies, expandable citation cards (filename + page + snippet), feedback buttons, and user-friendly error banners using safe DOM APIs (`textContent`).
