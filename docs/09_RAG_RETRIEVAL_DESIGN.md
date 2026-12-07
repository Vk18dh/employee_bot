# 09. RAG Retrieval Design

## 1. Retrieval Philosophy

HR policy queries combine **exact corporate terminology** (e.g., `"casual leave"`, `"Form 16"`, `"30 days"`, `"public holidays 2026"`) with **paraphrased employee intent** (e.g., *"Can I work from another city?"*, *"What happens if I show up late?"*). Pure vector search can miss exact policy codes or numbers, while pure keyword search fails on synonyms. Therefore, **Hybrid Search** in Azure AI Search is the mandatory retrieval baseline.

---

## 2. Retrieval Modes Supported

1. **Keyword Search (BM25):** Full-text lexical matching over `content`, `section_title`, and `source_filename`.
2. **Vector Search (HNSW Cosine):** Dense semantic similarity matching between query embedding (`content_vector`) and indexed chunk embeddings.
3. **Hybrid Search (Default MVP Mode):** Executes both BM25 keyword search and vector search in parallel inside Azure AI Search and merges rankings using **Reciprocal Rank Fusion (RRF)**.
4. **Optional Semantic Ranker (Post-MVP / Tier-Dependent):** If the provisioned Azure AI Search tier supports Semantic Ranker (Basic/Standard with semantic configuration enabled), `query_type="semantic"` can be toggled via config to re-rank the top hybrid candidates. *Must not be assumed enabled on Free tier.*

---

## 3. Query Embedding Workflow

1. Receive sanitized user question from `ChatService` (after `InputGuardrail` passes).
2. *(Optional multi-turn enhancement)*: If client sends recent conversation history and the follow-up uses pronouns (e.g., *"How many days is that?"*), only rewrite/augment the retrieval query using deterministic context rules or a tightly constrained query-contextualization step—never altering policy meaning. For MVP, prepend the prior user turn topic only when the current question is an ambiguous follow-up.
3. Generate a single `1536`-dimension vector via the **same** `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` used during ingestion.

---

## 4. Top-K Selection & Relevance Thresholding

- **Candidate Retrieval (`RETRIEVAL_TOP_K`):** Default `top_k = 5` (configurable between `1` and `10`). Fetch `k_nearest_neighbors = max(top_k * 2, 10)` in vector search so RRF fusion has sufficient candidates before truncating to `top_k`.
- **Minimum Score Threshold (`RETRIEVAL_MIN_SCORE_THRESHOLD`):**
  - Azure AI Search RRF hybrid scores typically range around `0.01`–`0.05` (whereas pure cosine vector scores range `0.0`–`1.0`, and semantic reranker scores range `0.0`–`4.0`).
  - **Architectural Rule:** Because Azure AI Search RRF scores are rank-based rather than calibrated `[0, 1]` probabilities, the retrieval layer must normalize or apply a **mode-aware threshold** (e.g., evaluating either vector similarity sub-threshold or calibrated hybrid score / semantic reranker score when enabled) and log raw search scores during evaluation tuning so legitimate matches are not mistakenly dropped!
  - Let's document `RETRIEVAL_MIN_SCORE_THRESHOLD` explicitly as calibrated per scoring mode during Phase 2 RAG evaluation (defaulting to a conservative hybrid RRF cutoff or vector-score check).

---

## 5. Metadata Filtering & Authorization-Aware Retrieval

Every search query constructs a safe parameterized OData `$filter` string (strictly validated against an allowlist of categories/values to prevent OData filter injection):

- **Baseline Active Filter:** `is_active eq true`
- **Optional Category Filter:** `and policy_category eq '<validated_category>'` (when user/UI specifies a category filter).
- **Authorization Filter (Future Entra ID RBAC):** `and access_roles/any(r: search.in(r, '<user_roles>', ','))` — ensuring an employee only retrieves documents their role is permitted to see, enforced at the search engine query level rather than via LLM prompt instructions.

---

## 6. Source & Page Number Tracking (Citation Generation)

Every `RetrievedChunk` carries:
- `chunk_id`
- `document_id`
- `source_filename`
- `section_title`
- `page_number` (integer or `None`)
- `score`
- `excerpt` (truncated clean snippet, e.g., first 220 characters for UI citation preview)

### Citation Assembly Rules
1. Only chunks actually included in `ContextBuilder` and referenced (or directly supporting the answer) are returned in `ChatResponse.citations`.
2. Deduplicate identical `(source_filename, page_number)` pairs in the final UI citation list while preserving the highest-scoring excerpt.
3. Format inline references consistently in LLM context as `[Source: <source_filename>, Page <page_number>]` (or `[Source: <source_filename>, Section <section_title>]` when `page_number` is `None`).

---

## 7. Retrieval Failure & Low-Confidence Handling

| Failure Condition | Retrieval Layer Behavior | Downstream Chat Behavior |
| :--- | :--- | :--- |
| **Zero results returned** | Return empty list `[]` | `RAGPipeline` skips LLM call; returns canonical `insufficient_evidence` response |
| **All results below relevance threshold** | Return empty list `[]` + log `low_relevance_drop` | Skips LLM call; avoids feeding noisy chunks that could trigger hallucination |
| **Azure AI Search HTTP timeout / 5xx** | Retry once/twice with backoff; if still failing raise `ExternalServiceError` | API returns `503 Service Unavailable` with `request_id` (never fakes an answer) |
| **Embedding API failure** | Raise `ExternalServiceError` (or optional graceful fallback to keyword-only search if configured, logged as degraded mode) | Default strict mode: return `503` so quality doesn't silently degrade without visibility |
