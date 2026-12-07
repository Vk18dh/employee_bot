# 16. Implementation Roadmap

Implementation is organized into **6 independently verifiable phases**, starting only after Phase 1 (Architecture) receives explicit approval (`APPROVED – PROCEED TO PHASE 2`).

---

## Phase 1: Architecture & Documentation *(Current Phase — Complete)*
- **Objective:** Establish directory layout, config templates, Pylint standards, and complete architectural documentation.
- **Deliverables:** `docs/01`–`18`, `README.md`, `.env.example`, `.gitignore`, `.pylintrc`, `pyproject.toml`, `requirements*.txt`, `LICENSE`.
- **Verification:** All 18 docs non-empty, diagrams consistent, zero Python application code written.

---

## Phase 2: Core Foundation, Configuration & Health API
- **Objective:** Implement configuration loading, structured logging, exception handling, `UserContext` security primitives, internal models, API schemas, and FastAPI skeleton with `/health`.
- **Files/Modules Affected:**
  - `backend/app/config/settings.py`
  - `backend/app/core/logging.py`, `exceptions.py`, `security.py`, `telemetry.py`
  - `backend/app/models/*`, `backend/app/schemas/*`
  - `backend/app/services/health_service.py`
  - `backend/app/api/routes/health.py`, `backend/app/api/router.py`, `dependencies.py`, `backend/main.py`
  - `backend/tests/unit/test_settings.py`, `test_security.py`, `tests/integration/test_health_api.py`
- **Dependencies:** Phase 1 approved; Python `.venv` created and `requirements-dev.txt` installed.
- **Verification Criteria:** `uvicorn` starts locally; `GET /api/v1/health` returns `200`; `pytest` unit tests pass; `pylint backend/app` >= 9.0/10.
- **Completion Condition:** App boots cleanly with `.env` validation and zero business-logic stubs leaking errors.

---

## Phase 3: Document Storage & Ingestion Pipeline
- **Objective:** Implement private Blob Storage client, PDF/DOCX/TXT extractors, token-aware chunker, metadata/hash enricher, batch embedder, Azure AI Search index manager, and CLI ingestion scripts.
- **Files/Modules Affected:**
  - `backend/app/utils/hashing.py`, `tokens.py`, `text.py`
  - `backend/app/ingestion/blob_storage.py`, `extractors.py`, `chunker.py`, `embedder.py`, `search_indexer.py`, `pipeline.py`
  - `backend/app/services/document_service.py`
  - `backend/app/api/routes/documents.py`
  - `scripts/create_search_index.py`, `scripts/ingest_documents.py`
  - `sample_documents/*` (synthetic HR policies)
  - `backend/tests/unit/test_extractors.py`, `test_chunker.py`, `test_ingestion_pipeline.py`
- **Dependencies:** Phase 2 complete; Azure Blob Storage, AI Search, and OpenAI embedding deployment provisioned in Azure Portal for live verification.
- **Verification Criteria:** Unit tests validate PDF page preservation, DOCX headings, overlap math, and stale-chunk deletion; live CLI script indexes `sample_documents/` cleanly into Azure AI Search; `pylint` >= 9.0/10.
- **Completion Condition:** Documents can be uploaded, listed, re-indexed idempotently, and deleted via `/documents` and CLI scripts.

---

## Phase 4: Retrieval Engine, Prompts, Guardrails & RAG Chat API
- **Objective:** Implement hybrid retrieval, token-budgeted context construction, controlled system prompts, input/output guardrails, Azure OpenAI chat client, `/chat`, and `/feedback`.
- **Files/Modules Affected:**
  - `backend/app/prompts/system_prompts.py`
  - `backend/app/retrieval/search_retriever.py`
  - `backend/app/rag/context_builder.py`, `llm_client.py`, `pipeline.py`
  - `backend/app/guardrails/input_guardrails.py`, `output_guardrails.py`
  - `backend/app/services/chat_service.py`, `feedback_service.py`
  - `backend/app/api/routes/chat.py`, `feedback.py`
  - `backend/tests/unit/test_guardrails.py`, `test_retrieval.py`, `test_rag_pipeline.py`
  - `backend/tests/integration/test_chat_api.py`
- **Dependencies:** Phase 3 complete (indexed sample policies available for end-to-end validation).
- **Verification Criteria:** All 8 benchmark HR questions return grounded cited answers; unindexed questions return `insufficient_evidence`; injection tests blocked; `pytest` coverage >= 80%; `pylint` >= 9.0/10.
- **Completion Condition:** Complete `/api/v1/chat` and `/api/v1/feedback` workflows verified end-to-end.

---

## Phase 5: Vanilla Web Frontend (`HTML5 / CSS3 / Vanilla JS`)
- **Objective:** Build accessible browser chatbot UI with conversation state, citation display, loading/error states, quick HR prompts, and feedback controls.
- **Files/Modules Affected:**
  - `frontend/index.html`
  - `frontend/assets/css/styles.css`
  - `frontend/assets/js/apiClient.js`, `stateManager.js`, `uiRenderer.js`, `app.js`
  - `frontend/assets/images/*`
  - Static mount wiring in `backend/main.py`
- **Dependencies:** Phase 4 API stable.
- **Verification Criteria:** Manual browser verification across desktop/mobile viewports; XSS-safe rendering confirmed; citations, loading spinner, error banner, and feedback buttons work end-to-end against FastAPI.
- **Completion Condition:** Employee can open browser, ask policy questions, inspect page citations, and submit feedback without console errors.

---

## Phase 6: RAG Evaluation, Hardening & Production Readiness
- **Objective:** Execute formal RAG evaluation suite, tune retrieval thresholds, harden error/retry handling, and prepare Entra ID & Application Insights integration hooks.
- **Files/Modules Affected:**
  - `scripts/evaluate_rag.py`
  - `backend/tests/integration/test_rag_evaluation.py`
  - Observability/Entra ID adapter refinement in `core/security.py`, `core/telemetry.py`
- **Dependencies:** Phases 2–5 complete.
- **Verification Criteria:** >= 90% Recall@5, 100% refusal on absent policies, 100% prompt-injection defense on eval suite, `pylint` >= 9.0/10, coverage >= 80%.
- **Completion Condition:** MVP signed off for pilot deployment.
