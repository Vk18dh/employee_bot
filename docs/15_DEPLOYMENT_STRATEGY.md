# 15. Deployment Strategy

## 1. Local Development Strategy

During Phase 2 development and MVP testing, the system runs locally as a single FastAPI ASGI process serving both the `/api/v1/*` JSON endpoints and the static `frontend/` assets (via FastAPI `StaticFiles` mount), eliminating CORS complexity during local development.

### Local Setup Summary (For Phase 2+)
1. Create Python 3.11+ virtual environment (`.venv`).
2. Install `requirements-dev.txt`.
3. Provision Azure Blob Storage, Azure AI Search, and Azure OpenAI manually via Azure Portal.
4. Copy `.env.example` to `.env` and populate Azure configuration values.
5. Run `scripts/create_search_index.py` and `scripts/ingest_documents.py` against `sample_documents/` (or uploaded blobs).
6. Launch FastAPI locally with `uvicorn main:app --reload --host 127.0.0.1 --port 8000` from `backend/`.

---

## 2. Target Future Azure Deployment Architecture

For enterprise production hosting, the recommended deployment model uses managed Azure PaaS / container services with zero local `.env` files in the cloud:

| Component | Recommended Azure Target | Alternative | Rationale |
| :--- | :--- | :--- | :--- |
| **FastAPI Backend** | **Azure Container Apps** (or **Azure App Service for Linux**) | Azure Kubernetes Service (overkill for MVP) | Built-in HTTPS, autoscaling, Managed Identity, and clean containerization |
| **Static Frontend** | **Azure Static Web Apps** or served via Container Apps / Blob static site | CDN + Azure Storage | Global TLS edge caching and clean separation from API scaling |
| **Secrets & Config** | **Azure Key Vault** + Container Apps environment bindings | App Service Configuration | Eliminates plaintext keys; pairs with Managed Identity |
| **Identity & Access** | **Microsoft Entra ID** + **System-Assigned Managed Identity** | — | Passwordless access to Blob Storage, AI Search, and Azure OpenAI |
| **Observability** | **Azure Application Insights** + Log Analytics | — | Tracks P95 latency, token costs, and error traces |

---

## 3. Environment Promotion Flow

```text
Local Dev (.env + sample_documents)
   │
   ▼  (Git PR -> Pylint >= 9.0 + Pytest >= 80% coverage)
Staging / UAT (Azure Container Apps + Staging Search Index + Entra ID Test App)
   │
   ▼  (RAG Evaluation Golden Suite Passed + HR Sign-Off)
Production (Azure Container Apps + Managed Identity + Key Vault + App Insights)
```

---

## 4. Production Readiness Checklist (Pre-Go-Live)

- [ ] `AUTH_ENABLED=true` and Microsoft Entra ID JWT validation active.
- [ ] Managed Identities enabled for Blob Storage (`Storage Blob Data Reader/Contributor`), AI Search (`Search Index Data Contributor`), and Azure OpenAI (`Cognitive Services OpenAI User`).
- [ ] `ALLOWED_ORIGINS` restricted strictly to the production frontend origin (no `*` wildcard).
- [ ] Blob container verified private (`AllowBlobPublicAccess = false`).
- [ ] Azure Application Insights connected and alert rules configured for `5xx` spikes and P95 latency > 5s.
- [ ] Azure OpenAI TPM rate limits sized for expected concurrent employee traffic.
