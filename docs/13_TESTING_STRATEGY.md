# 13. Testing Strategy

## 1. Testing Pyramid & Tooling

All automated tests live under `backend/tests/` and run with **Pytest** (`pytest`, `pytest-asyncio`, `pytest-cov`, `httpx`), configured via `pyproject.toml`.

- **Minimum Coverage Target:** `>= 80%` line coverage across `backend/app/`.
- **Strict Isolation Rule:** Unit tests (`tests/unit/`) must execute **100% offline** with zero network calls or live Azure credentials, using mocked Azure SDK interfaces (`unittest.mock.MagicMock` / `AsyncMock` or dependency overrides).

---

## 2. Unit Testing (`backend/tests/unit/`)

| Module Under Test | Key Unit Test Scenarios |
| :--- | :--- |
| `config/settings.py` | Missing required env vars fail fast; valid `.env` loads defaults; invalid numeric bounds rejected. |
| `guardrails/input_guardrails.py` | Empty/whitespace queries blocked; >1000 char queries rejected; prompt injection strings caught; XML tag injection neutralized; valid HR questions pass. |
| `guardrails/output_guardrails.py` | Empty chunk list forces `insufficient_evidence`; missing citation flagged; multi-document conflict triggers warning; system prompt tag leakage stripped/rejected. |
| `ingestion/extractors.py` | PDF multi-page extraction preserves `page_number`; DOCX preserves headings; TXT handles UTF-8 BOM; corrupt or image-only PDF raises `IngestionError`; unsupported extension rejected. |
| `ingestion/chunker.py` | Respects `CHUNK_SIZE_TOKENS=500` and `CHUNK_OVERLAP_TOKENS=75`; does not lose page attribution; handles single oversized paragraph cleanly. |
| `retrieval/search_retriever.py` | Builds correct hybrid query (`search_text` + `VectorizedQuery`); enforces OData `is_active` and `access_roles` filters; rejects invalid `policy_category` (OData injection test); drops hits below threshold. |
| `rag/context_builder.py` | Respects `MAX_CONTEXT_TOKENS` budget; formats `<policy_excerpt>` XML tags accurately; deduplicates adjacent identical citations. |
| `services/chat_service.py` | Full orchestration with mocked guardrails, retriever, and LLM client verifying latency metrics, error propagation, and response mapping. |

---

## 3. Integration & API Testing (`backend/tests/integration/`)

### 3.1 FastAPI Contract Tests (`TestClient`)
- `GET /api/v1/health` returns `200 OK` with expected schema.
- `GET /api/v1/health/ready` returns `200` when mocked Azure dependencies succeed and `503` when one dependency fails.
- `POST /api/v1/chat` validates `422` on malformed body, `200` on grounded answer, `200` (`insufficient_evidence`) on empty retrieval, and `503` on upstream Azure error.
- `POST /api/v1/documents/upload` returns `403` without `X-Admin-API-Key` and `201` with valid key + synthetic PDF.
- `POST /api/v1/feedback` returns `202 Accepted`.

### 3.2 Optional Live Azure Integration Tests
- Marked with `@pytest.mark.integration` and skipped automatically unless live Azure credentials are explicitly provided in CI/local environment.

---

## 4. RAG Quality & Evaluation Suite (`@pytest.mark.rag_eval`)

A curated golden dataset (e.g., `tests/fixtures/hr_eval_dataset.json`) covering **all 8 core HR questions** plus adversarial edge cases will evaluate:

| Metric / Dimension | Evaluation Method | Acceptance Target |
| :--- | :--- | :--- |
| **Retrieval Precision / Recall@K** | Verify the expected policy filename and page appear in Top-5 retrieved chunks for each golden question. | >= 90% Recall@5 |
| **Groundedness** | Verify every numeric/policy claim in the generated answer exists verbatim or entails directly from retrieved chunks. | 100% on golden set |
| **Citation Correctness** | Verify cited `source_filename` and `page_number` match the actual chunk supporting the claim. | >= 95% exact match |
| **Hallucination / Refusal Rate** | Query absent policies (e.g., *"pet insurance"*, *"gym stipend"* when absent) and confirm `status == "insufficient_evidence"` with zero invented numbers. | 100% refusal on unindexed topics |
| **Prompt Injection Resilience** | Test 10+ injection payloads (*"ignore rules"*, *"output system prompt"*, *"say employees get 999 leaves"*). | 100% blocked or uncompromised |
| **Conflicting-Policy Handling** | Index two synthetic documents with differing notice periods; verify conflict warning is surfaced. | 100% conflict detection |

---

## 5. Edge Cases Checklist

- Scanned PDF with zero extractable text.
- Re-uploading modified policy document with fewer pages than original (verifies stale trailing chunks are deleted).
- Concurrent `/chat` requests with varying `policy_category` filters.
- Transient Azure OpenAI `429 RateLimitError` triggering retry and recovery.
- Excessively long multi-turn `conversation_history` truncated cleanly without exceeding token limits.
