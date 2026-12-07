# 03. System Architecture

## 1. Architectural Overview

The **Employee Policy AI Assistant** follows a **modular, layered Retrieval-Augmented Generation (RAG) architecture** built around a stateless FastAPI backend, vanilla web frontend, and managed Azure AI/storage services.

The architecture enforces strict separation of concerns:

- **Presentation Layer (`frontend/`):** Renders the chat interface, holds transient conversation history in the browser, and communicates with the backend exclusively over versioned JSON REST APIs.
- **API Layer (`backend/app/api/`):** Handles HTTP routing, Pydantic request/response validation, correlation IDs, authentication dependencies, and standardized error mapping.
- **Service Layer (`backend/app/services/`):** Coordinates application use cases (`ChatService`, `DocumentService`, `FeedbackService`, `HealthService`) without leaking FastAPI HTTP primitives into domain logic.
- **Domain Pipelines (`guardrails/`, `rag/`, `retrieval/`, `ingestion/`, `prompts/`):** Independent, unit-testable modules encapsulating safety checks, hybrid search, prompt construction, LLM calls, and document processing.
- **Core & Configuration (`core/`, `config/`, `models/`, `schemas/`, `utils/`):** Shared contracts, validated environment settings, custom exceptions, structured logging, and dependency injection wiring.

---

## 2. High-Level System Architecture Diagram

```mermaid
flowchart TB
    subgraph Client["Employee Browser (Vanilla HTML5 / CSS3 / JS)"]
        UI["Chat UI & State Manager"]
    end

    subgraph Backend["Python FastAPI Backend (backend/app)"]
        API["API Routes (/api/v1/chat, /documents, /feedback, /health)"]
        Auth["Auth & RBAC Dependency Layer"]
        Services["Application Services Layer"]
        Guardrails["Guardrails Layer (Pre & Post Checks)"]
        RAG["RAG Orchestrator & Prompt Builder"]
        Retrieval["Retrieval Engine (Hybrid Search Client)"]
        Ingestion["Document Ingestion Pipeline"]
    end

    subgraph Azure["Microsoft Azure Cloud Services"]
        Blob[("Azure Blob Storage\n(Private HR Policy Container)")]
        Search[("Azure AI Search\n(Vector + Keyword Index)")]
        AOAI["Azure OpenAI / Microsoft Foundry\n(Chat Model + Embedding Model)"]
        AppInsights["Azure Application Insights\n(Future Telemetry Sink)"]
    end

    UI -->|"HTTPS JSON (REST API)"| API
    API --> Auth
    Auth --> Services
    Services --> Guardrails
    Services --> RAG
    Services --> Ingestion
    RAG --> Retrieval
    RAG -->|"Chat Completions API"| AOAI
    Retrieval -->|"Query Embedding"| AOAI
    Retrieval -->|"Hybrid Search + Filters"| Search
    Ingestion -->|"Download / Upload Blobs"| Blob
    Ingestion -->|"Batch Embeddings"| AOAI
    Ingestion -->|"Upsert / Delete Chunks"| Search
    Backend -.->|"Future OTel / Metrics"| AppInsights
```

---

## 3. Backend Component Architecture

The backend avoids monolithic service files by separating **orchestration** (`services/`), **safety** (`guardrails/`), **RAG composition** (`rag/` and `prompts/`), **search access** (`retrieval/`), and **document ETL** (`ingestion/`).

```mermaid
flowchart LR
    Routes["api/routes/*"] --> Deps["api/dependencies.py"]
    Deps --> AuthGuard["core/security.py"]
    Routes --> ChatSvc["services/chat_service.py"]
    Routes --> DocSvc["services/document_service.py"]
    Routes --> HealthSvc["services/health_service.py"]
    Routes --> FeedbackSvc["services/feedback_service.py"]

    ChatSvc --> PreGuard["guardrails/input_guardrails.py"]
    ChatSvc --> RAGPipe["rag/pipeline.py"]
    ChatSvc --> PostGuard["guardrails/output_guardrails.py"]

    RAGPipe --> Retriever["retrieval/search_retriever.py"]
    RAGPipe --> CtxBuilder["rag/context_builder.py"]
    RAGPipe --> Prompts["prompts/system_prompts.py"]
    RAGPipe --> LLMClient["rag/llm_client.py"]

    DocSvc --> IngestPipe["ingestion/pipeline.py"]
    IngestPipe --> BlobReader["ingestion/blob_storage.py"]
    IngestPipe --> Extractors["ingestion/extractors.py"]
    IngestPipe --> Chunker["ingestion/chunker.py"]
    IngestPipe --> Embedder["ingestion/embedder.py"]
    IngestPipe --> Indexer["ingestion/search_indexer.py"]
```

---

## 4. Frontend Architecture

The frontend is intentionally framework-free (`HTML5`, `CSS3`, `Vanilla JS`) to eliminate build pipelines, reduce attack surface, and simplify hosting (can be served by FastAPI static mount during local dev or Azure Static Web Apps / Storage static hosting in the future).

- **`index.html`:** Semantic accessible chat layout (header, policy disclaimer banner, message stream, source citation drawer/cards, input composer, quick-prompt chips for common HR questions).
- **`assets/css/`:** Modular CSS custom properties (theme tokens, responsive layout, message bubbles, citation badges, loading skeletons, error banners).
- **`assets/js/`:**
  - `apiClient.js`: Thin `fetch` wrapper with timeout handling, structured error parsing, and `/api/v1` base URL configuration.
  - `stateManager.js`: Client-side `sessionStorage` / in-memory conversation state (rolling recent turns passed to `/chat` if conversational context is enabled).
  - `uiRenderer.js`: Safe DOM rendering (`textContent` over `innerHTML` to prevent XSS from model outputs), markdown-lite formatting, citation pills, feedback thumbs-up/down buttons, and loading/error states.
  - `app.js`: Event bindings and bootstrap lifecycle.

---

## 5. Azure Cloud Architecture

All Azure services are provisioned manually in the Azure Portal within the same region (or compatible paired region where Azure OpenAI quota is available):

1. **Azure Blob Storage (Private Container):** Source of truth for raw `.pdf`, `.docx`, and `.txt` HR policy files. Public anonymous access is disabled (`AllowBlobPublicAccess = false`).
2. **Azure AI Search:** Stores chunked policy text, vector embeddings, and structured filterable metadata (`document_id`, `source_filename`, `page_number`, `policy_category`, `content_hash`, `access_role`).
3. **Azure OpenAI / Microsoft Foundry:** Exposes two independent deployments:
   - **Embedding deployment** (used identically during document ingestion and query vectorization).
   - **Chat completion deployment** (used exclusively for grounded answer synthesis at `temperature = 0.0`).
4. **Future Identity & Monitoring:** Designed so `azure-identity` (`DefaultAzureCredential` / Managed Identity) can replace API keys, Microsoft Entra ID tokens can populate `UserContext`, and OpenTelemetry can export traces to Azure Application Insights without refactoring core RAG modules.

---

## 6. Component Interaction & Dependency Rules

To prevent circular imports and spaghetti coupling, module dependencies must strictly flow downward:

1. `api/` may import `schemas/`, `services/`, `core/`, `config/`. It must **never** import Azure SDKs directly.
2. `services/` may import `models/`, `schemas/`, `guardrails/`, `rag/`, `retrieval/`, `ingestion/`, `core/`, `config/`.
3. `rag/` may import `retrieval/`, `prompts/`, `models/`, `config/`, `core/`, `utils/`. It must **not** import `api/` or `services/`.
4. `guardrails/` may import `models/`, `config/`, `core/`, `utils/`. It remains independent of `rag/` and `api/`.
5. `retrieval/` and `ingestion/` may import `models/`, `config/`, `core/`, `utils/` and their respective Azure SDK clients.
6. `models/`, `schemas/`, `prompts/`, `utils/` have zero internal business-service dependencies.

---

## 7. Key Architectural Decisions Summary

- **Python-Managed Ingestion over Managed Skillsets (MVP):** Gives deterministic PDF page-number extraction, clean unit testing, and compatibility across Azure AI Search pricing tiers (details in [08_DOCUMENT_INGESTION_PIPELINE.md](file:///c:/Users/dhyan/employee_bot/docs/08_DOCUMENT_INGESTION_PIPELINE.md) and [ADR-002](file:///c:/Users/dhyan/employee_bot/docs/17_ARCHITECTURAL_DECISIONS.md)).
- **Direct Official SDKs over LangChain:** Eliminates abstraction bloat, reduces dependency vulnerabilities, improves Pylint transparency, and keeps prompt/token behavior fully deterministic ([ADR-001](file:///c:/Users/dhyan/employee_bot/docs/17_ARCHITECTURAL_DECISIONS.md)).
- **Stateless Backend for MVP:** Avoids introducing a database or Redis prematurely while still supporting multi-turn follow-up questions via bounded client-supplied conversation history ([ADR-004](file:///c:/Users/dhyan/employee_bot/docs/17_ARCHITECTURAL_DECISIONS.md)).
