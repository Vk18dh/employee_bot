# 04. Folder Structure

## 1. Repository Root Layout

The workspace root (`c:\Users\dhyan\employee_bot`, representing the `employee-policy-ai-assistant` repository) organizes backend code, frontend static assets, architecture documentation, operational scripts, sample HR documents, and project configuration cleanly at the top level.

```text
employee_bot/                         # Repository root (employee-policy-ai-assistant)
├── backend/                          # Python FastAPI backend & automated test suite
│   ├── app/                          # Core application package
│   │   ├── api/                      # HTTP transport layer (FastAPI routers & dependencies)
│   │   │   └── routes/               # Resource-grouped endpoint modules
│   │   ├── config/                   # Pydantic settings & environment configuration
│   │   ├── core/                     # Cross-cutting infrastructure (logging, exceptions, auth)
│   │   ├── guardrails/               # Input & output safety, injection & grounding checks
│   │   ├── ingestion/                # Blob download, parsing, chunking, embedding, indexing
│   │   ├── models/                   # Internal domain models (chunks, user context, results)
│   │   ├── prompts/                  # Versioned system & context prompt templates
│   │   ├── rag/                      # RAG orchestration, context packing, LLM client
│   │   ├── retrieval/                # Azure AI Search hybrid query & relevance evaluation
│   │   ├── schemas/                  # Pydantic HTTP API request/response schemas
│   │   ├── services/                 # Use-case orchestration services
│   │   └── utils/                    # Stateless pure helpers (hashing, token counting, text)
│   ├── tests/                        # Pytest test suite
│   │   ├── unit/                     # Fast isolated unit tests with mocked Azure SDKs
│   │   └── integration/              # FastAPI TestClient & optional Azure sandbox tests
│   └── main.py                       # (Phase 2) FastAPI ASGI entry point & static mount
├── frontend/                         # Vanilla HTML5 / CSS3 / JavaScript UI
│   ├── assets/
│   │   ├── css/                      # Stylesheets (layout, theme, chat & citation styles)
│   │   ├── js/                       # Modular client scripts (API, state, renderer, app)
│   │   └── images/                   # Static SVG/PNG icons & branding assets
│   └── index.html                    # (Phase 2) Single-page chatbot entry document
├── docs/                             # Architecture & engineering documentation (01–18)
├── sample_documents/                 # Synthetic, non-confidential HR policy files for testing
├── scripts/                          # Operational CLI scripts (index setup, batch ingestion)
├── .env.example                      # Documented environment variable template
├── .gitignore                        # Git exclusions (secrets, venvs, caches, logs)
├── .pylintrc                         # Pylint static analysis configuration
├── LICENSE                           # MIT License
├── pyproject.toml                    # Pytest, coverage, and project metadata configuration
├── README.md                         # Onboarding & project guide
├── requirements-dev.txt              # Development, linting, and testing dependencies
└── requirements.txt                  # Minimal production runtime dependencies
```

> **Note on Architectural Phase:** During Phase 1 (Architecture), implementation files (`backend/main.py`, `backend/app/**/*.py`, `frontend/index.html`, `scripts/*.py`) are intentionally omitted so no application logic is written prior to architectural sign-off. The directory tree is pre-created to lock module boundaries.

---

## 2. Directory-by-Directory Responsibility Specification

### 2.1 Root Files
- **`.env.example`**: Defines all required/optional environment variable keys with safe placeholders. *Must never contain real secrets.*
- **`.gitignore`**: Excludes `.env`, virtualenvs, bytecode, test/coverage artifacts, logs, and IDE files.
- **`.pylintrc` & `pyproject.toml`**: Centralizes Pylint rules, Pytest discovery (`pythonpath = ["backend"]`), and coverage thresholds (`fail_under = 80`).
- **`requirements.txt` & `requirements-dev.txt`**: Strictly separates runtime dependencies from developer tooling (`pylint`, `pytest`, `httpx`).

### 2.2 `backend/app/api/` and `backend/app/api/routes/`
- **Responsibility:** HTTP routing, request parsing, dependency injection wiring, status codes, and OpenAPI metadata.
- **Belongs Inside:** `dependencies.py`, `router.py`, and route modules (`health.py`, `chat.py`, `documents.py`, `feedback.py`).
- **Must NOT Be Placed Inside:** Business rules, Azure SDK calls, prompt strings, or chunking logic.
- **Depended On By:** `backend/main.py`.

### 2.3 `backend/app/config/`
- **Responsibility:** Loading and validating environment variables at startup using `pydantic-settings`.
- **Belongs Inside:** `settings.py` (`AppSettings`, cached `get_settings()` provider).
- **Must NOT Be Placed Inside:** Hardcoded keys, runtime state, or HTTP route handlers.
- **Depended On By:** Almost all `app/` modules via dependency injection.

### 2.4 `backend/app/core/`
- **Responsibility:** Cross-cutting application infrastructure.
- **Belongs Inside:** Structured logging setup (`logging.py`), custom domain exception hierarchy (`exceptions.py`), FastAPI exception handlers, correlation-ID middleware, authentication/RBAC dependency stubs (`security.py`), and telemetry/metrics hooks (`telemetry.py`).
- **Must NOT Be Placed Inside:** HR policy logic, Azure Search queries, or LLM prompts.
- **Depended On By:** `api/`, `services/`, `rag/`, `retrieval/`, `ingestion/`, `guardrails/`.

### 2.5 `backend/app/schemas/` vs `backend/app/models/`
To prevent overlap between external HTTP contracts and internal domain objects:
- **`schemas/`** contains **API-facing Pydantic models** defining exact JSON payloads (`ChatRequest`, `ChatResponse`, `CitationSchema`, `DocumentMetadataResponse`, `FeedbackRequest`, `ErrorResponse`, `HealthResponse`). Only `api/` and `services/` map to/from `schemas/`.
- **`models/`** contains **internal domain entities** (`DocumentChunk`, `RetrievedChunk`, `GuardrailDecision`, `IngestionResult`, `RAGResult`, `UserContext`). Internal pipelines (`rag/`, `retrieval/`, `ingestion/`, `guardrails/`) exchange `models/`, never HTTP `schemas/`.

### 2.6 `backend/app/services/`
- **Responsibility:** High-level application use-case orchestration (`ChatService`, `DocumentService`, `FeedbackService`, `HealthService`).
- **Belongs Inside:** Coordinating guardrails + RAG pipeline, coordinating document upload + ingestion, aggregating health checks, and mapping domain results to API schemas.
- **Must NOT Be Placed Inside:** FastAPI `Request`/`Response` objects, raw HTTP exceptions, or low-level PDF parsing.
- **Depended On By:** `api/routes/`.

### 2.7 `backend/app/guardrails/`
- **Responsibility:** Independent safety and policy-compliance validation before and after LLM invocation.
- **Belongs Inside:** Input validation (empty/oversized queries, prompt injection heuristics, HR domain relevance check) and output validation (refusal verification, citation requirement enforcement, conflicting-policy detection).
- **Must NOT Be Placed Inside:** Azure Blob Storage logic or FastAPI routing.
- **Depended On By:** `services/chat_service.py`.

### 2.8 `backend/app/retrieval/`
- **Responsibility:** Querying Azure AI Search and evaluating retrieval quality.
- **Belongs Inside:** Search client wrapper, query embedding call coordination, hybrid search query builder (keyword + vector + OData metadata filters), score threshold filtering, and source/page citation normalization.
- **Must NOT Be Placed Inside:** LLM chat completion prompts or document parsing.
- **Depended On By:** `rag/`, `services/health_service.py`.

### 2.9 `backend/app/rag/`
- **Responsibility:** Orchestrating retrieval-augmented answer generation.
- **Belongs Inside:** `RAGPipeline`, token-budgeted context builder, Azure OpenAI chat completion wrapper, and inline citation parser.
- **Must NOT Be Placed Inside:** Document upload/Blob ingestion code or HTTP route logic.
- **Depended On By:** `services/chat_service.py`.

### 2.10 `backend/app/ingestion/`
- **Responsibility:** End-to-end document ingestion and re-indexing from Azure Blob Storage into Azure AI Search.
- **Belongs Inside:** Blob Storage client wrapper, format extractors (`.pdf`, `.docx`, `.txt`), page-aware chunker, metadata extractor, batch embedding generator, and Azure AI Search index uploader/deleter.
- **Must NOT Be Placed Inside:** Chat prompt logic or user-facing chat endpoints.
- **Depended On By:** `services/document_service.py` and `scripts/`.

### 2.11 `backend/app/prompts/`
- **Responsibility:** Centralized, versioned prompt templates and refusal messages.
- **Belongs Inside:** System prompt text, context-injection template, insufficient-evidence refusal constants, and conflict-disclosure instructions.
- **Must NOT Be Placed Inside:** SDK client calls or business logic.
- **Depended On By:** `rag/`, `guardrails/`.

### 2.12 `backend/app/utils/`
- **Responsibility:** Pure, stateless utility functions with zero side effects.
- **Belongs Inside:** `tiktoken` token counter, SHA-256 content hash helper, whitespace/text sanitizer, and latency timer helpers.
- **Must NOT Be Placed Inside:** Azure clients, global mutable state, or configuration Singletons.
- **Depended On By:** Any `app/` layer as needed.

### 2.13 `backend/tests/`
- **`tests/unit/`:** Fast, offline tests mocking Azure Blob, Azure AI Search, and Azure OpenAI clients.
- **`tests/integration/`:** FastAPI `TestClient` API tests and optional gated RAG evaluation / Azure sandbox integration tests.

### 2.14 `frontend/`, `sample_documents/`, `scripts/`, `docs/`
- **`frontend/`:** Static web client (`index.html`, `assets/css/`, `assets/js/`, `assets/images/`). Must contain zero server-side secrets.
- **`sample_documents/`:** Synthetic HR policies (e.g., `annual_leave_policy.pdf`, `remote_work_policy.docx`, `holiday_calendar_2026.txt`) used for local verification. Must never contain real employee PII or proprietary corporate secrets.
- **`scripts/`:** Developer/operator CLI utilities (e.g., `create_search_index.py`, `ingest_documents.py`, `evaluate_rag.py`) reusing `backend/app/` modules.
- **`docs/`:** Complete architectural, operational, and design reference (`01`–`18`).
