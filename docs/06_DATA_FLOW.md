# 06. Data Flow

This document traces every major runtime and ingestion data path across the Employee Policy AI Assistant, including sequence interactions with Azure services and error handling paths.

---

## 1. Document Ingestion Pipeline Flow

HR Administrators (or the operational CLI script in `scripts/`) ingest HR policy files stored in private Azure Blob Storage into Azure AI Search.

```mermaid
flowchart LR
    A["HR Policy File (PDF / DOCX / TXT)"] -->|"Upload to Private Container"| B[("Azure Blob Storage")]
    B -->|"Download Blob Bytes + Metadata"| C["Text Extractor (pypdf / python-docx / UTF-8)"]
    C -->|"Page-Aware Text + Headings"| D["Token-Aware Chunker (500 tokens / 75 overlap)"]
    D -->|"Compute SHA-256 Hash + Metadata"| E["Metadata Enricher"]
    E -->|"Batch Texts"| F["Azure OpenAI Embedding Model"]
    F -->|"1536-dim Vectors"| G["Search Indexer"]
    G -->|"1. Delete Old Chunks by document_id"| H[("Azure AI Search Index")]
    G -->|"2. Upsert New Chunks + Vectors"| H
```

### Step-by-Step Ingestion Data Flow
1. **Upload / Trigger:** An HR Admin uploads a document (via `POST /api/v1/documents/upload` or direct Azure Portal upload followed by `POST /api/v1/documents/ingest`).
2. **Idempotency Check:** `IngestionPipeline` computes the SHA-256 `content_hash` of the blob and compares it against existing indexed metadata for that `document_id`. If unchanged (and `force_reindex=false`), the file is skipped to save embedding cost.
3. **Extraction:** Text is extracted cleanly per page (for PDF) or per structural paragraph block (for DOCX/TXT). Empty or corrupted documents fail fast with a structured `IngestionError`.
4. **Chunking:** Text is segmented into ~500-token chunks with 75-token overlap, attaching `document_id`, `source_filename`, `page_number`, `chunk_index`, `policy_category`, `effective_date`, `content_hash`, and `access_role` (`employee` by default).
5. **Embedding:** Chunks are sent in batches (e.g., 16–32 chunks per call) to the Azure OpenAI embedding deployment.
6. **Atomic-Style Re-Indexing:** Existing chunks matching `document_id eq '<id>'` are deleted from Azure AI Search before uploading the new chunk batch, preventing orphaned policy rules when a policy shrinks.

---

## 2. RAG Question-Answering Pipeline Flow

```mermaid
flowchart LR
    Q["Employee Question"] --> IG["Input Guardrails (Empty / Length / Injection / Scope)"]
    IG -->|"Pass"| QE["Azure OpenAI Query Embedding"]
    IG -->|"Blocked"| REF1["Safe Refusal / Validation Message"]
    QE -->|"Keyword + Vector + Filter"| HS[("Azure AI Search Hybrid Query")]
    HS -->|"Top-K Hits"| TH{"Any Chunk >= Min Score Threshold?"}
    TH -->|"No"| REF2["Insufficient Evidence Response (No LLM Guess)"]
    TH -->|"Yes"| CB["Context Builder (Token Budget + Source Tags)"]
    CB -->|"System Prompt + Context + Question"| LLM["Azure OpenAI Chat Model (temp=0.0)"]
    LLM -->|"Draft Answer"| OG["Output Guardrails (Citation / Conflict / Grounding)"]
    OG -->|"Verified"| RES["Grounded Answer + Citations"]
```

---

## 3. End-to-End API Interaction Sequence

```mermaid
sequenceDiagram
    autonumber
    actor Emp as Employee Browser
    participant API as FastAPI Route (/api/v1/chat)
    participant Svc as ChatService
    participant Guard as Guardrails (In/Out)
    participant Ret as SearchRetriever
    participant Search as Azure AI Search
    participant AOAI as Azure OpenAI

    Emp->>API: POST /api/v1/chat {question, history}
    API->>API: Validate ChatRequest (Pydantic) & assign request_id
    API->>Svc: process_question(request, user_context)
    Svc->>Guard: validate_input(question)
    alt Input Blocked (empty / injection / off-topic)
        Guard-->>Svc: GuardrailDecision(allowed=false, reason)
        Svc-->>API: ChatResponse(status="blocked_input" or "out_of_scope")
        API-->>Emp: 200 OK or 400 Bad Request
    else Input Allowed
        Svc->>Ret: retrieve(question, user_context)
        Ret->>AOAI: embeddings.create(question)
        AOAI-->>Ret: query_vector
        Ret->>Search: hybrid_search(text, query_vector, top_k, filter)
        Search-->>Ret: ranked search hits
        Ret-->>Svc: list[RetrievedChunk] (filtered by min_score)
        alt Zero Qualifying Chunks
            Svc-->>API: ChatResponse(status="insufficient_evidence", citations=[])
            API-->>Emp: 200 OK (Explicit insufficient-info reply)
        else Qualifying Chunks Found
            Svc->>AOAI: chat.completions.create(system_prompt + context + question)
            AOAI-->>Svc: generated answer + token usage
            Svc->>Guard: validate_output(answer, retrieved_chunks)
            Guard-->>Svc: GuardrailDecision(verified, conflict_warning)
            Svc-->>API: ChatResponse(status="answered", answer, citations, request_id)
            API-->>Emp: 200 OK JSON Response
        end
    end
```

---

## 4. Azure Service Communication Summary

| Caller Module | Target Azure Service | Protocol / SDK | Purpose |
| :--- | :--- | :--- | :--- |
| `ingestion/blob_storage.py` | Azure Blob Storage | HTTPS via `azure-storage-blob` | Read/write/list/delete policy files in private container |
| `ingestion/embedder.py` | Azure OpenAI | HTTPS via `openai.AzureOpenAI` | Generate chunk embeddings in batches |
| `ingestion/search_indexer.py` | Azure AI Search | HTTPS via `azure-search-documents` | Create index, delete stale chunks, upload chunk documents |
| `retrieval/search_retriever.py` | Azure OpenAI + AI Search | HTTPS via `openai` & `azure-search-documents` | Vectorize user query and run hybrid search |
| `rag/llm_client.py` | Azure OpenAI | HTTPS via `openai.AzureOpenAI` | Generate context-grounded policy answer |

---

## 5. Error-Handling Flow

All exceptions are caught centrally in FastAPI exception handlers (`backend/app/core/exceptions.py`) so stack traces and internal Azure secrets are never leaked to the browser.

```mermaid
flowchart TD
    Req["Incoming HTTP Request"] --> Val{"Pydantic Validation Passes?"}
    Val -->|"No"| E422["422 Unprocessable Entity (VALIDATION_ERROR)"]
    Val -->|"Yes"| Auth{"Auth Check Passes?"}
    Auth -->|"No"| E401["401/403 Auth Error (UNAUTHORIZED / FORBIDDEN)"]
    Auth -->|"Yes"| Exec["Execute Service Pipeline"]
    Exec --> Outcome{"Exception Raised?"}
    Outcome -->|"None"| OK["200 / 201 Success Response"]
    Outcome -->|"GuardrailViolationError"| E400["400 / Safe Refusal Payload"]
    Outcome -->|"DocumentNotFoundError"| E404["404 Not Found (DOCUMENT_NOT_FOUND)"]
    Outcome -->|"Azure Timeout / 429 / 5xx"| Retry["Bounded Exponential Backoff (max 2 retries)"]
    Retry -->|"Recovered"| OK
    Retry -->|"Still Failing"| E502["502 / 503 Service Unavailable (UPSTREAM_AZURE_ERROR)"]
    Outcome -->|"Unhandled Exception"| E500["500 Internal Server Error + Correlation ID Logged"]
```

### Error Payload Contract
Every non-2xx error returns a uniform JSON envelope containing `error_code`, `message` (safe for end users), `request_id` (for log lookup), and optional field-level `details` for validation errors.
