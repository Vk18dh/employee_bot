# 11. API Specification

> **Architectural Contract Notice:** All endpoints below define the Phase 2 FastAPI contract under base prefix `/api/v1`. No endpoints are implemented in Phase 1.

---

## 1. Common Conventions

- **Base URL Prefix:** `/api/v1` (configurable via `API_PREFIX`)
- **Content-Type:** `application/json` (except `POST /api/v1/documents/upload` which uses `multipart/form-data`)
- **Correlation Header:** Every response includes `X-Request-ID` (echoed from request if provided, otherwise generated UUIDv4).

### Standard Error Response Schema (`ErrorResponse`)
```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Question must not be empty.",
    "request_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
    "details": [
      {
        "field": "question",
        "issue": "String should have at least 3 characters"
      }
    ]
  }
}
```

---

## 2. Health Check Endpoints

### 2.1 Liveness Check
- **Endpoint:** `GET /api/v1/health`
- **Auth:** Public (Employee / Infrastructure probe)
- **Response (`200 OK`):**
```json
{
  "status": "ok",
  "app_name": "Employee Policy AI Assistant",
  "version": "0.1.0",
  "environment": "development"
}
```

### 2.2 Readiness Check (Downstream Azure Dependencies)
- **Endpoint:** `GET /api/v1/health/ready`
- **Auth:** Public (or restricted detail behind Admin key if needed)
- **Response (`200 OK` when healthy, `503 Service Unavailable` when degraded):**
```json
{
  "status": "ready",
  "dependencies": {
    "blob_storage": "ok",
    "azure_ai_search": "ok",
    "azure_openai": "ok"
  },
  "timestamp": "2026-12-04T06:15:00Z"
}
```

---

## 3. Chat Endpoint

### 3.1 Ask Policy Question
- **Endpoint:** `POST /api/v1/chat`
- **Auth:** Employee (MVP open; future Entra ID Bearer JWT)
- **Request Schema (`ChatRequest`):**
```json
{
  "question": "How many annual leaves are available per year?",
  "conversation_history": [
    {
      "role": "user",
      "content": "Tell me about company leave policies."
    },
    {
      "role": "assistant",
      "content": "Company leave policies cover annual, sick, and parental leave..."
    }
  ],
  "policy_category": null
}
```
  - `question` (`string`, required, 3–1000 chars after trim)
  - `conversation_history` (`list[HistoryTurn]`, optional, max 6 turns / 3 exchanges)
  - `policy_category` (`string | null`, optional allowlisted filter: `leave | benefits | remote_work | holidays | conduct | general`)

- **Response Schema (`200 OK` - `ChatResponse`):**
```json
{
  "request_id": "c7a1f3d0-6f4b-4b64-a35a-11b8f28f4e10",
  "status": "answered",
  "answer": "Full-time employees are entitled to 20 days of paid annual leave per calendar year [Annual_Leave_Policy.pdf, Page 2].",
  "citations": [
    {
      "document_id": "annual-leave-policy-pdf",
      "source_filename": "Annual_Leave_Policy.pdf",
      "page_number": 2,
      "section_title": "Annual Leave Entitlement",
      "excerpt": "Full-time employees accrue 20 days of paid annual leave per calendar year...",
      "relevance_score": 0.89
    }
  ],
  "warnings": [],
  "metadata": {
    "retrieval_latency_ms": 210,
    "llm_latency_ms": 940,
    "total_latency_ms": 1185,
    "token_usage": {
      "prompt_tokens": 612,
      "completion_tokens": 48,
      "total_tokens": 660
    }
  }
}
```
  - `status` enum values: `"answered"` | `"insufficient_evidence"` | `"blocked_input"` | `"out_of_scope"` | `"policy_conflict"`
- **Error Status Codes:**
  - `400 Bad Request`: Malformed JSON or disallowed input structure.
  - `422 Unprocessable Entity`: Pydantic validation failure (e.g., empty `question`, oversized history).
  - `502 Bad Gateway` / `503 Service Unavailable`: Azure OpenAI or Azure AI Search upstream failure.

---

## 4. Document Management Endpoints (HR Administrator)

> **Authorization:** Requires `X-Admin-API-Key` header in MVP (mapped to `HR Administrator` Entra ID role in production). Missing/invalid credentials return `401 Unauthorized` or `403 Forbidden`.

### 4.1 List Indexed / Stored Documents
- **Endpoint:** `GET /api/v1/documents`
- **Response (`200 OK`):**
```json
{
  "documents": [
    {
      "document_id": "annual-leave-policy-pdf",
      "source_filename": "Annual_Leave_Policy.pdf",
      "policy_category": "leave",
      "chunk_count": 14,
      "effective_date": "2026-01-01",
      "ingested_at": "2026-12-04T05:30:00Z"
    }
  ],
  "total": 1
}
```

### 4.2 Upload & Ingest Policy Document
- **Endpoint:** `POST /api/v1/documents/upload`
- **Content-Type:** `multipart/form-data`
- **Form Fields:** `file` (`.pdf`, `.docx`, `.txt`, max 20 MB), `policy_category` (optional string), `effective_date` (optional `YYYY-MM-DD`), `force_reindex` (bool, default `false`)
- **Response (`201 Created`):**
```json
{
  "document_id": "annual-leave-policy-pdf",
  "source_filename": "Annual_Leave_Policy.pdf",
  "status": "indexed",
  "chunks_indexed": 14,
  "chunks_deleted": 0,
  "content_hash": "e3b0c44298fc1c14..."
}
```
- **Error Status Codes:** `400` (unsupported file type / empty extractable text), `401`/`403` (unauthorized), `413` (file exceeds max size), `502`/`503` (Azure failure).

### 4.3 Trigger Re-Ingestion from Blob Storage
- **Endpoint:** `POST /api/v1/documents/ingest`
- **Request Schema:**
```json
{
  "blob_name": null,
  "force_reindex": false
}
```
  - When `blob_name` is `null`, scans the configured `hr-policies` container and ingests all new or hash-changed documents.
- **Response (`200 OK`):** Summary counts (`processed`, `skipped`, `failed`, `results[]`).

### 4.4 Delete Policy Document
- **Endpoint:** `DELETE /api/v1/documents/{document_id}`
- **Response (`200 OK`):**
```json
{
  "document_id": "annual-leave-policy-pdf",
  "status": "deleted",
  "chunks_removed": 14,
  "blob_deleted": true
}
```
- **Error Status Codes:** `404 Not Found` if `document_id` does not exist in Blob Storage or Search index.

---

## 5. Feedback Endpoint

### 5.1 Submit Response Feedback
- **Endpoint:** `POST /api/v1/feedback`
- **Auth:** Employee
- **Request Schema (`FeedbackRequest`):**
```json
{
  "request_id": "c7a1f3d0-6f4b-4b64-a35a-11b8f28f4e10",
  "rating": "helpful",
  "category": "accurate_citation",
  "comment": "Clear answer with exact page reference."
}
```
  - `rating` enum: `"helpful"` | `"not_helpful"`
  - `comment`: optional string (max 500 chars)
- **Response (`202 Accepted`):**
```json
{
  "status": "recorded",
  "request_id": "c7a1f3d0-6f4b-4b64-a35a-11b8f28f4e10"
}
```
  - Note: In MVP (no database), feedback is recorded via structured audit logging and telemetry events; future phases may persist this to Azure Cosmos DB or Application Insights custom events.
