# 08. Document Ingestion Pipeline

## 1. Purpose

The Document Ingestion Pipeline transforms raw HR policy documents stored in private Azure Blob Storage into searchable, page-attributed, vector-indexed chunks inside Azure AI Search.

---

## 2. Evaluation: Azure AI Search Integrated Vectorization vs. Python-Managed Ingestion

Per architectural review, we evaluated two ingestion approaches:

### Option A: Azure AI Search Integrated Vectorization (Blob Indexer + Skillset + Index Projections)
Azure AI Search offers built-in **Indexers** connected to Blob Storage, paired with **Skillsets** (`SplitSkill` for chunking and `AzureOpenAIEmbeddingSkill` for embeddings) and **Index Projections** to populate vector fields automatically.

- **Advantages:** Managed scheduling/change-tracking inside Azure, zero Python chunking/embedding orchestration code for large corpora.
- **Limitations & Constraints:**
  1. **Pricing Tier & Quota Dependencies:** Integrated vectorization skillsets, Managed Identity connections, and document-cracking size limits depend on the Azure AI Search SKU (Free tier has tight 50 MB / 3-index / skillset execution limits and lacks production SLA or Managed Identity reliability; Basic/Standard tiers impose specific per-skillset/document limits—always verify in Azure Portal).
  2. **IAM Complexity:** Requires configuring System-Assigned Managed Identity on Azure AI Search with `Storage Blob Data Reader` on Storage and `Cognitive Services OpenAI User` on Azure OpenAI before indexing works.
  3. **Reduced Page-Number & HR Metadata Control:** Built-in `SplitSkill` operates on merged extracted text, making exact per-page attribution (`page_number`) and custom HR metadata enrichment (policy category, section headings) harder to guarantee consistently across PDF/DOCX/TXT.
  4. **Local Testability:** Skillset definitions run only inside Azure cloud; they cannot be unit-tested offline in Pytest.

### Option B: Python Application-Managed Ingestion Pipeline (Selected for MVP)
Our `backend/app/ingestion/` package pulls files from private Blob Storage via `azure-storage-blob`, extracts text deterministically, chunks with page/section attribution, generates embeddings via `openai.AzureOpenAI`, and upserts to Azure AI Search via `azure-search-documents`.

- **Why Selected for MVP:** Guarantees exact PDF `page_number` citations, works across all Azure AI Search tiers supporting vector indexes, requires zero Managed Identity skillset wiring for MVP, is 100% unit-testable offline, and handles deterministic delete-before-upsert re-indexing.
- **Future Migration Path:** If the corpus grows beyond several thousand policy files, Option A can be adopted later using the same Azure AI Search index schema.

---

## 3. Supported File Formats & Extraction Strategy

| Format | Extension | Library | Page Tracking | Extraction Strategy |
| :--- | :--- | :--- | :--- | :--- |
| **PDF** | `.pdf` | `pypdf` | Yes (1-based page index) | Iterate `reader.pages`, extract text per page, normalize whitespace, tag each page segment with `page_number`. Detect empty text (e.g., scanned PDF) and raise descriptive `IngestionError` (OCR deferred). |
| **Word** | `.docx` | `python-docx` | Logical section / `null` (or `0`) | Extract paragraphs and tables in document order; preserve `Heading 1/2/3` styles as `section_title` metadata. Since DOCX lacks fixed page breaks without Word layout rendering, store `page_number = null` and rely on `section_title`. |
| **Plain Text** | `.txt` | Python stdlib (`utf-8`) | `null` | Decode UTF-8 (with BOM handling), normalize line endings, detect markdown/uppercase section headers if present. |

---

## 4. Chunking Strategy & Overlap

- **Unit of Measurement:** Tokens (measured via `tiktoken` `cl100k_base` encoding, aligning with OpenAI embedding token limits).
- **Target Chunk Size (`CHUNK_SIZE_TOKENS`):** `500` tokens.
- **Chunk Overlap (`CHUNK_OVERLAP_TOKENS`):** `75` tokens (~15% overlap).
- **Boundary-Aware Splitting:**
  1. Split text hierarchically by paragraph (`\n\n`), then sentence (`. `), then token window if a single paragraph/table exceeds 500 tokens.
  2. Never merge text from *different PDF pages* without recording the primary `page_number` (or page range, e.g., `page_number` = starting page of the chunk) so citations remain accurate.
  3. Prepend lightweight contextual header (`Document: <title> | Section: <section>`) or keep it in metadata fields so embeddings capture policy context.

---

## 5. Azure AI Search Index & Metadata Schema

| Field Name | Type | Searchable | Filterable | Sortable | Retrievable | Purpose |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `chunk_id` | `Edm.String` (Key) | No | Yes | No | Yes | Deterministic key: `<document_id>_p<page>_c<idx>` |
| `document_id` | `Edm.String` | No | Yes | No | Yes | Stable slug/identifier of source blob (used for cleanup/re-index) |
| `source_filename` | `Edm.String` | Yes | Yes | No | Yes | Original filename displayed in citations (e.g., `Leave_Policy_2026.pdf`) |
| `blob_path` | `Edm.String` | No | Yes | No | Yes | Blob path in `hr-policies` container |
| `policy_category` | `Edm.String` | No | Yes | No | Yes | Category tag (`leave`, `benefits`, `remote_work`, `conduct`, `general`) |
| `section_title` | `Edm.String` | Yes | No | No | Yes | Nearest extracted heading |
| `page_number` | `Edm.Int32` | No | Yes | Yes | Yes | 1-based PDF page number (`null` for DOCX/TXT) |
| `chunk_index` | `Edm.Int32` | No | No | Yes | Yes | Sequential index within document |
| `effective_date` | `Edm.String` | No | Yes | Yes | Yes | ISO date (`YYYY-MM-DD`) if supplied in blob metadata/frontmatter |
| `content_hash` | `Edm.String` | No | Yes | No | Yes | SHA-256 hash of raw source bytes for idempotent change detection |
| `is_active` | `Edm.Boolean` | No | Yes | No | Yes | Soft-activation flag (`true` for current policies) |
| `access_roles` | `Collection(Edm.String)` | No | Yes | No | Yes | RBAC filter list (default `["employee", "hr_admin"]`) for future Entra ID |
| `content` | `Edm.String` | Yes | No | No | Yes | Actual policy chunk text (BM25 keyword searchable) |
| `content_vector` | `Collection(Edm.Single)` | Vector (`1536` dims) | No | No | No | HNSW cosine vector embedding (not returned in text payload to save bandwidth) |
| `ingested_at` | `Edm.DateTimeOffset` | No | Yes | Yes | Yes | UTC ingestion timestamp |

---

## 6. Embedding Generation

- **Batching:** Send chunks in batches of 16–32 texts to `AzureOpenAI.embeddings.create()`.
- **Validation:** Verify returned vector length equals `AZURE_OPENAI_EMBEDDING_DIMENSIONS` (`1536`).
- **Rate-Limit Handling:** Catch HTTP `429` (`RateLimitError`) and retry with bounded exponential backoff + jitter (max 3 attempts).

---

## 7. Indexing, Updates, and Re-Indexing Strategy

1. **Idempotent Skip:** Before extracting/embedding, query Azure AI Search for `document_id eq '<id>'` (`top=1`, select `content_hash`). If `content_hash` matches the blob's SHA-256 and `force_reindex=False`, skip re-embedding.
2. **Document Update / Replace:**
   - Upload new file version to Blob Storage (overwriting or storing with updated metadata).
   - Fetch all existing `chunk_id` keys where `document_id eq '<id>'`.
   - Upload new chunk batch first *or* delete old chunks then upload new chunks cleanly (recommended: upload new chunks if key scheme uses version/hash or delete-then-upload inside a tracked document job, logging count of deleted vs. uploaded chunks).
   - **Recommended Clean Pattern:** Include a short `hash_prefix` or delete all old `chunk_id`s matching `document_id eq '<id>'` first, then upload new chunks in batches of up to 1000 via `SearchClient.upload_documents()`.
3. **Document Deletion:** Deleting a document via HR Admin API removes both the blob in Azure Blob Storage and all chunks matching `document_id` in Azure AI Search.

---

## 8. Ingestion Error Handling

- **Unsupported Extension / Corrupted File:** Rejected before Azure OpenAI calls; returns structured error identifying the filename.
- **Image-Only / Empty Extracted Text:** Fails explicitly with warning `"No extractable text found; scanned PDFs require OCR"` rather than indexing empty chunks.
- **Partial Batch Failure:** Track per-document status (`succeeded`, `skipped`, `failed`) in `IngestionResult` so one malformed file does not crash a bulk folder ingestion run.
