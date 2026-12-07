# 07. Azure Infrastructure

> **Important Provisioning Note:** No Azure resources exist yet. All Azure services must be created and configured manually via the **Azure Portal** before running integration tests or production workloads. Never commit real endpoints, API keys, or connection strings into source control.

---

## 1. Required Azure Resources Overview

| Azure Service | Purpose in Architecture | Recommended MVP Tier | Production Consideration |
| :--- | :--- | :--- | :--- |
| **Azure Blob Storage** | Private repository for original HR policy files (`.pdf`, `.docx`, `.txt`) | Standard General Purpose v2 (LRS) | Enable versioning, soft delete, and ZRS/GRS redundancy |
| **Azure AI Search** | Hybrid keyword + vector search index storing chunk text, embeddings, and metadata | Basic (or Free *subject to tier limits*) | Standard S1+ for higher storage, replicas, and SLA |
| **Azure OpenAI / Microsoft Foundry** | Hosts Chat Completion model and Text Embedding model deployments | Pay-As-You-Go (Standard deployment) | Provisioned Throughput (PTU) or higher TPM quota for scale |
| **Azure Application Insights** *(Future)* | Distributed tracing, latency, token usage, and error monitoring | Deferred (post-MVP) | Connect via OpenTelemetry + `APPLICATIONINSIGHTS_CONNECTION_STRING` |

---

## 2. Service-by-Service Design Details

### 2.1 Azure Blob Storage
- **Account Kind:** StorageV2 (General Purpose v2).
- **Container Name:** `hr-policies` (configurable via `AZURE_STORAGE_CONTAINER_NAME`).
- **Public Access Level:** **Private (no anonymous access)** (`AllowBlobPublicAccess = Disabled` at storage account level).
- **Recommended Folder Convention Inside Container:**
  - `active/` — Current effective HR policies.
  - `archive/` — Superseded versions retained for compliance (excluded from active ingestion).
- **Security:** TLS 1.2 minimum enforced; HTTPS-only traffic enabled.

### 2.2 Azure AI Search
- **Index Name:** `hr-policies-index` (configurable via `AZURE_SEARCH_INDEX_NAME`).
- **API Version Target:** `2024-07-01` (or latest stable supported by `azure-search-documents>=11.5.0`).
- **Vector Search Profile:** HNSW (`cosine` similarity metric), matching the exact dimension of the chosen embedding model (e.g., `1536` for `text-embedding-3-small` or `text-embedding-ada-002`).
- **Pricing & Tier Limitations (Verify in Azure Portal Before Provisioning):**
  - **Free (F0) Tier:** Strictly capped (e.g., 50 MB storage, max 3 indexes, shared multi-tenant cluster, no SLA, limited/no Managed Identity or high-throughput indexer features). Suitable only for tiny proof-of-concept tests if vector index limits are satisfied in your region.
  - **Basic Tier:** Dedicated capacity, supports vector search and larger document counts, optional Semantic Ranker (billed separately / limited free tier queries—verify current Azure pricing sheet).
  - **Standard (S1+) Tier:** Recommended for enterprise production (higher storage, scale-out partitions/replicas for high availability, full private endpoint and Managed Identity support).
  - *Because our MVP uses a Python-managed ingestion pipeline instead of Azure AI Search Integrated Vectorization skillsets, the core architecture remains compatible with lower tiers while still supporting future migration to S1+.*

### 2.3 Azure OpenAI / Microsoft Foundry
- **Model Deployments Required (2 separate deployments):**
  1. **Chat Completion Model (`AZURE_OPENAI_CHAT_DEPLOYMENT`):**
     - Recommended: `gpt-4o-mini` (cost-efficient, fast, strong instruction-following for RAG) or `gpt-4o` (higher reasoning accuracy for complex multi-policy synthesis).
  2. **Embedding Model (`AZURE_OPENAI_EMBEDDING_DEPLOYMENT`):**
     - Recommended: `text-embedding-3-small` (1536 dimensions, strong accuracy/cost ratio) or `text-embedding-ada-002` (1536 dimensions).
     - *Critical Constraint:* `AZURE_OPENAI_EMBEDDING_DIMENSIONS` must match the Azure AI Search vector field `dimensions` exactly. Changing embedding models later requires full index re-creation and re-embedding.

---

## 3. Resource Dependencies & Region Compatibility

```mermaid
flowchart LR
    RG["Azure Resource Group (e.g., rg-hr-policy-bot-dev)"]
    RG --> ST["Storage Account (Blob)"]
    RG --> SRCH["Azure AI Search"]
    RG --> AOAI["Azure OpenAI / Foundry"]
```

### Region Compatibility Guidelines
- **Do not assume every Azure OpenAI model is available in every region.** Check **Azure OpenAI Model Availability by Region** in Azure Portal / Microsoft Foundry before choosing the resource group region.
- Co-locate **Storage Account**, **Azure AI Search**, and **Azure OpenAI** in the **same region** (e.g., East US, East US 2, Sweden Central, West Europe—whichever supports both your required chat and embedding models in your subscription) to minimize cross-region latency and data egress charges.
- If Azure OpenAI must reside in a different region due to subscription quota, document the cross-region latency impact and keep Blob Storage and Azure AI Search in the same region as the future FastAPI app host.

---

## 4. Required Environment Variables Mapping

| Variable Name | Service | Purpose |
| :--- | :--- | :--- |
| `AZURE_STORAGE_CONNECTION_STRING` | Blob Storage | Primary MVP authentication for private blob read/write |
| `AZURE_STORAGE_ACCOUNT_NAME` | Blob Storage | Account identifier (used with `DefaultAzureCredential` in production) |
| `AZURE_STORAGE_CONTAINER_NAME` | Blob Storage | Target private container (`hr-policies`) |
| `AZURE_SEARCH_ENDPOINT` | AI Search | Base HTTPS URL (`https://<name>.search.windows.net`) |
| `AZURE_SEARCH_API_KEY` | AI Search | Admin key (for ingestion/index creation) or query key |
| `AZURE_SEARCH_INDEX_NAME` | AI Search | Target search index name (`hr-policies-index`) |
| `AZURE_SEARCH_API_VERSION` | AI Search | REST API version string |
| `AZURE_OPENAI_ENDPOINT` | Azure OpenAI | Base HTTPS URL (`https://<name>.openai.azure.com/`) |
| `AZURE_OPENAI_API_KEY` | Azure OpenAI | Subscription API key (replaced by Managed Identity later) |
| `AZURE_OPENAI_API_VERSION` | Azure OpenAI | API version (`2024-10-21` or supported version) |
| `AZURE_OPENAI_CHAT_DEPLOYMENT` | Azure OpenAI | Exact deployment name (not model name if customized) |
| `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` | Azure OpenAI | Exact embedding deployment name |
| `AZURE_OPENAI_EMBEDDING_DIMENSIONS` | Azure OpenAI / Search | Vector dimension size (`1536`) |

---

## 5. Manual Azure Portal Setup Instructions

1. **Create a Resource Group:**
   - Open Azure Portal -> **Resource groups** -> **Create**.
   - Choose a region confirmed to support your Azure OpenAI models.
2. **Create Azure Storage Account:**
   - Search **Storage accounts** -> **Create**.
   - Select **Standard** performance, **LRS** redundancy (for dev/MVP).
   - Under **Advanced** -> uncheck **Allow enabling anonymous access on individual containers**, enforce **Minimum TLS version 1.2**.
   - After deployment, go to **Data storage -> Containers** -> **+ Container** -> name: `hr-policies` -> Public access level: **Private (no anonymous access)**.
   - Copy the **Connection string** from **Security + networking -> Access keys** into your local `.env` (never commit).
3. **Create Azure AI Search:**
   - Search **Azure AI Search** -> **Create**.
   - Select the same Resource Group and Region; choose **Basic** (or verify **Free** tier suitability).
   - After deployment, copy the **Url** (`Overview`) and **Primary admin key** (`Settings -> Keys`) into `.env`.
   - *(Note: The search index schema itself will be created programmatically in Phase 2 via `scripts/create_search_index.py` or auto-initialized during ingestion.)*
4. **Create Azure OpenAI / Microsoft Foundry Resource:**
   - Search **Azure OpenAI** -> **Create** (note: Azure OpenAI access may require subscription approval).
   - After deployment, open **Azure AI Foundry / Model deployments**:
     - Deploy Chat model (e.g., `gpt-4o-mini`) and record its **Deployment name**.
     - Deploy Embedding model (e.g., `text-embedding-3-small`) and record its **Deployment name**.
   - Under **Keys and Endpoint**, copy **Endpoint** and **Key 1** into `.env`.
