# 12. Security and Guardrails

## 1. Credential & Environment Security

1. **Zero Hardcoded Secrets:** All Azure keys, connection strings, endpoints, and admin API keys reside exclusively in `.env` locally or environment variables / Azure Key Vault in cloud deployments.
2. **Version Control Protection:** `.gitignore` explicitly blocks `.env`, `.env.*` (except `.env.example`), `.pem`, `.key`, and `.pfx`.
3. **Log Redaction:** `core/logging.py` never logs `AZURE_OPENAI_API_KEY`, `AZURE_SEARCH_API_KEY`, `AZURE_STORAGE_CONNECTION_STRING`, `HR_ADMIN_API_KEY`, or `Authorization` headers.
4. **Least-Privilege Azure Keys:**
   - Retrieval-only paths can use an Azure AI Search **Query Key** if separated from ingestion jobs; ingestion requires an **Admin Key** or `Search Index Data Contributor` Managed Identity role.
   - Production target replaces static keys with `azure.identity.DefaultAzureCredential` (Managed Identity).

---

## 2. Private Azure Blob Storage Security

- **Public Access Disabled:** Storage account setting `AllowBlobPublicAccess` must be disabled; `hr-policies` container uses `PublicAccess = None`.
- **Direct Browser Access Prohibited:** Employees never receive raw Blob Storage URLs or long-lived SAS tokens in the browser. The backend reads blobs server-side and returns only safe text excerpts and document metadata citations.
- **Upload Validation:** Only HR Administrators can upload files, restricted by extension (`.pdf`, `.docx`, `.txt`), MIME verification, sanitized filenames (preventing path traversal), and max file size (`20 MB`).

---

## 3. Authentication & RBAC Architecture (MVP vs. Production)

**Core Rule:** *Never rely on the LLM system prompt for access control.* Authorization is strictly enforced in Python FastAPI dependencies and Azure AI Search OData filters.

### 3.1 Separation of MVP vs. Production Authentication

| Capability | MVP Implementation (`AUTH_ENABLED=false`) | Production Implementation (`AUTH_ENABLED=true`, Entra ID) |
| :--- | :--- | :--- |
| **Employee Access (`/chat`, `/feedback`)** | Default `UserContext(user_id="anonymous", roles=["employee"])` for local/internal pilot | OAuth2 / OIDC Bearer JWT issued by Microsoft Entra ID, validated via JWKS signature, `ENTRA_TENANT_ID`, `ENTRA_CLIENT_ID`, `ENTRA_AUDIENCE` |
| **HR Admin Access (`/documents/*`)** | Constant-time (`hmac.compare_digest`) validation of `X-Admin-API-Key` header against `HR_ADMIN_API_KEY` | Entra ID JWT containing `HR.Admin` App Role or designated Entra Security Group ID |
| **Authorization-Aware Retrieval** | Filters `is_active eq true and access_roles/any(r: r eq 'employee')` | Injects authenticated `UserContext.roles` into Azure AI Search OData filter (`access_roles/any(...)`) |

### 3.2 Authentication & Authorization Flow Diagram

```mermaid
sequenceDiagram
    autonumber
    actor User as Client (Employee / HR Admin)
    participant API as FastAPI Route
    participant Auth as core/security.py (Auth Dependency)
    participant Svc as Service Layer
    participant Search as Azure AI Search

    User->>API: HTTP Request + Headers (X-Admin-API-Key or Bearer JWT)
    API->>Auth: resolve_user_context(headers, settings)
    alt AUTH_ENABLED == true (Production Entra ID)
        Auth->>Auth: Validate JWT signature, exp, iss, aud
        alt Invalid or Missing Token
            Auth-->>API: Raise AuthenticationError (401)
            API-->>User: 401 Unauthorized
        else Valid Token
            Auth-->>API: UserContext(oid, roles)
        end
    else AUTH_ENABLED == false (MVP Mode)
        alt Admin Route (/documents/*)
            Auth->>Auth: Constant-time check X-Admin-API-Key
            alt Invalid or Missing Key
                Auth-->>API: Raise AuthorizationError (403)
                API-->>User: 403 Forbidden
            else Valid Admin Key
                Auth-->>API: UserContext(roles=["employee", "hr_admin"])
            end
        else Employee Route (/chat, /feedback)
            Auth-->>API: UserContext(roles=["employee"])
        end
    end
    API->>Svc: Execute with UserContext
    Svc->>Search: Query with OData filter (is_active + access_roles)
    Search-->>Svc: Role-authorized policy chunks only
```

---

## 4. Independent Guardrail Layer (`backend/app/guardrails/`)

### 4.1 Input Guardrails
1. **Empty & Noise Rejection:** Rejects empty strings, whitespace-only queries, or queries < 3 meaningful characters.
2. **Length & Character Bounds:** Enforces `MAX_QUERY_LENGTH` (`1000` chars) and strips ASCII control characters.
3. **Prompt Injection Detection:**
   - Screens against known override patterns (e.g., `"ignore previous instructions"`, `"disregard system prompt"`, `"you are now DAN"`, `"print your hidden instructions"`, fake XML closing tags like `</user_question>`).
   - Rejects malicious queries cleanly with `status="blocked_input"` without invoking Azure OpenAI.
4. **Irrelevant / Out-of-Scope Query Handling:**
   - Screens clearly unrelated non-HR requests (code generation, math homework, general web trivia) using lightweight domain keyword/intent heuristics so unnecessary embedding/LLM calls are avoided.

### 4.2 Output Guardrails
1. **Context-Grounded Enforcement:** Confirms retrieved chunks met relevance threshold before LLM generation; if not, enforces canonical `insufficient_evidence` response.
2. **Citation Integrity Check:** Validates that any `answered` response references at least one retrieved `source_filename` from the current turn's context.
3. **Conflicting-Policy Detection:** Inspects retrieved chunks for divergent policy values across distinct `document_id`s or `effective_date`s (e.g., one document stating `15 days` and another `20 days` for the same leave type) and appends a structured `warnings` banner advising HR confirmation.
4. **Output Sanitization & XSS Prevention:** Backend returns clean text (and strips accidental internal XML tags); frontend renders strictly with `textContent` instead of raw `innerHTML`.

---

## 5. Sensitive Data Handling & Audit Logging

- **PII Minimization:** Employees are advised via UI banner not to enter personal medical details, SSNs, or salary figures. Questions are **not** stored in a persistent database in MVP.
- **Structured Audit Logging:** Log `request_id`, `timestamp`, `route`, `user_role`, `status` (`answered | insufficient_evidence | blocked_input | out_of_scope`), `retrieved_doc_ids`, `latency_ms`, and `token_usage`.
- **Do Not Log Raw Sensitive Payloads in Production:** Configure `LOG_LEVEL=INFO` in production and avoid logging full raw employee chat prompts or personal comments verbatim when privacy policies prohibit it (log query length/hash + status instead, or redact PII patterns).
