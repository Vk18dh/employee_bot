# 17. Architectural Decisions (ADR Log)

This log records key architectural decisions, evaluated alternatives, rationale, and trade-offs.

---

## ADR-001: Direct Official SDKs Over LangChain / Orchestration Frameworks
- **Status:** Accepted
- **Context:** RAG applications can be built either directly on official provider SDKs (`openai`, `azure-search-documents`, `azure-storage-blob`) or via higher-level orchestration wrappers (e.g., LangChain).
- **Decision:** Use the **official `openai` (`AzureOpenAI`) and `azure-*` Python SDKs** directly with custom lightweight modules in `rag/`, `retrieval/`, and `ingestion/`.
- **Alternatives Considered:** LangChain, LlamaIndex.
- **Rationale:**
  - Full deterministic control over prompt XML structure, token counting (`tiktoken`), OData security filters, and error translation.
  - Zero hidden abstraction behavior, smaller dependency tree, fewer breaking upgrades, and cleaner Pylint static analysis.
- **Trade-offs:** We write ~200 lines of clean Python orchestration ourselves (chunking, context packing, batching) instead of importing pre-built wrappers, which is easily justified by maintainability and clarity.

---

## ADR-002: Python-Managed Ingestion Pipeline Over Azure AI Search Integrated Vectorization (MVP)
- **Status:** Accepted (Reversible post-MVP)
- **Context:** Azure AI Search supports Integrated Vectorization (Blob Indexer + `SplitSkill` + `AzureOpenAIEmbeddingSkill` + Index Projections).
- **Decision:** Implement a **Python-managed ingestion pipeline** (`backend/app/ingestion/`) for the MVP while preserving an index schema compatible with Azure AI Search best practices.
- **Alternatives Considered:** Azure AI Search Blob Indexer + Built-in Skillset.
- **Rationale:**
  - Exact 1-based PDF `page_number` preservation per chunk is critical for trustworthy HR policy citations.
  - Avoids SKU/tier restrictions and Managed Identity skillset configuration friction during initial MVP bring-up.
  - Enables 100% offline Pytest unit testing of extractors, chunkers, and re-index logic.
- **Trade-offs:** Ingestion runs on application compute (FastAPI / CLI script) rather than Azure Search scheduled indexer polls. If document count grows to thousands of files, we can migrate to Integrated Vectorization later without changing retrieval/RAG logic.

---

## ADR-003: Vanilla HTML5 / CSS3 / JavaScript Frontend Over React or Streamlit
- **Status:** Accepted
- **Context:** Need a clean browser chatbot UI for employees.
- **Decision:** Build the UI strictly using **HTML5, CSS3, and Vanilla JavaScript**.
- **Alternatives Considered:** React, Vue, Streamlit.
- **Rationale:** Matches explicit project constraints; eliminates Node.js build toolchains, npm supply-chain overhead, and Streamlit's server-coupled state model; cleanly separates frontend from FastAPI REST APIs.
- **Trade-offs:** Complex interactive admin dashboards are out of scope for MVP UI (admin operations use REST API / CLI scripts).

---

## ADR-004: Stateless Backend (No Database / No Redis) in MVP
- **Status:** Accepted
- **Context:** Many chatbots add PostgreSQL, Cosmos DB, or Redis early for chat logs and caching.
- **Decision:** Introduce **no database and no Redis** in the MVP. Keep client conversation history in browser `sessionStorage` (bounded recent turns sent per `/chat` request), documents in Azure Blob Storage, search chunks in Azure AI Search, and feedback/audit events in structured logs.
- **Alternatives Considered:** Adding SQLite/PostgreSQL or Redis in Phase 2.
- **Rationale:** Keeps infrastructure lean, eliminates schema migrations and connection management overhead, and honors the strict MVP scope constraint.
- **Trade-offs:** Multi-device persistent chat history and queryable feedback analytics require adding Azure Cosmos DB / Table Storage in a documented post-MVP phase.

---

## ADR-005: Hybrid Search (BM25 + Vector) as Default Retrieval Mode
- **Status:** Accepted
- **Context:** Policy questions mix exact identifiers/numbers (*"Form 16"*, *"20 days"*) with natural language paraphrases (*"Can I work remotely?"*).
- **Decision:** Use **Azure AI Search Hybrid Search** (`search_text` + `VectorizedQuery`) with RRF fusion as the default retrieval strategy, keeping Semantic Ranker optional/config-gated due to tier/pricing dependencies.
- **Alternatives Considered:** Vector-only search; keyword-only search.
- **Rationale:** Hybrid search consistently outperforms single-mode retrieval on enterprise policy corpora without requiring additional infrastructure.

---

## ADR-006: Code-Enforced Guardrails & RBAC Boundary (Never Prompt-Only)
- **Status:** Accepted
- **Context:** Relying solely on LLM system prompts for safety or document access control is vulnerable to prompt injection and model non-determinism.
- **Decision:** Implement an independent `guardrails/` layer (pre- and post-LLM checks), gate LLM invocation on minimum retrieval presence, and enforce role filtering via FastAPI `core/security.py` + Azure AI Search OData `$filter` expressions.
- **Rationale:** Defense-in-depth security and zero-hallucination reliability.

---

## ADR-007: MVP Admin API Key With `UserContext` Abstraction for Future Entra ID
- **Status:** Accepted
- **Context:** Enterprise production requires Microsoft Entra ID SSO and RBAC (`Employee` vs `HR Administrator`), while local/MVP development needs rapid testing before Entra ID app registration is configured.
- **Decision:** Introduce `UserContext` and `AuthProvider` abstractions in `core/security.py`, implementing `X-Admin-API-Key` validation for `/documents/*` in MVP (`AUTH_ENABLED=false`) and OAuth2/OIDC JWT validation (`AUTH_ENABLED=true`) in production.
- **Rationale:** Prevents rewriting `services/` and `retrieval/` when enabling Entra ID later.
