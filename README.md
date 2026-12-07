# Employee Policy AI Assistant

An enterprise-grade, modular **Retrieval-Augmented Generation (RAG)** chatbot built with **Python (FastAPI)**, **Azure AI Search**, **Azure Blob Storage**, and **Azure OpenAI** that enables employees to ask natural-language questions about company HR policies and receive accurate, context-grounded, source-cited answers.

> **Current Project Phase:** **Phase 1 — Architecture & Documentation Complete (Pre-Implementation)**  
> This repository currently contains the complete system architecture, directory scaffolding, configuration templates, Pylint/Pytest setup, and engineering documentation (`docs/01`–`18`). Application source code will be implemented in Phase 2+ following architectural approval.

---

## 1. Problem Statement

Company HR policies (annual leave, sick leave, remote work, public holidays, attendance rules, employee benefits, resignation notice periods, and approval workflows) are typically distributed across multiple PDF, DOCX, and TXT documents. Searching them manually slows down employees and creates repetitive HR support overhead, while using an ungrounded general-purpose LLM risks hallucinating inaccurate company policies.

The **Employee Policy AI Assistant** solves this by retrieving authoritative policy excerpts from private company storage and generating strictly grounded answers with verifiable document and page citations—refusing to speculate when evidence is missing.

---

## 2. Key Features

- **Context-Grounded HR Q&A:** Answers strictly from indexed company HR policies; explicitly communicates when insufficient information exists rather than inventing answers.
- **Hybrid Search Retrieval:** Combines BM25 keyword search and dense vector similarity search in Azure AI Search with metadata filtering.
- **Verifiable Citations:** Surfaces source document filename, section title, page number (for PDFs), and relevant excerpt.
- **Multi-Format Ingestion:** Supports `.pdf`, `.docx`, and `.txt` documents stored in a private Azure Blob Storage container, with SHA-256 idempotent re-indexing.
- **Independent Guardrail Layer:** Enforces empty/length validation, prompt-injection defense, off-topic screening, citation checks, and conflicting-policy warnings.
- **Enterprise-Ready Security Boundaries:** Separates `Employee` and `HR Administrator` responsibilities with a clean abstraction for future **Microsoft Entra ID** RBAC and **Azure Application Insights** telemetry.
- **Zero Unnecessary Bloat:** Lean stack using official Azure/OpenAI SDKs and framework-free **HTML5 / CSS3 / Vanilla JS** frontend.

---

## 3. System Architecture Overview

```text
Employee Browser (HTML5 / CSS3 / Vanilla JS)
        │  HTTPS JSON (/api/v1/*)
        ▼
FastAPI Backend (backend/app/)
  ├── api/routes/         -> HTTP validation, auth dependencies, error handling
  ├── services/           -> Chat, Document, Feedback, Health orchestration
  ├── guardrails/         -> Pre-LLM input & post-LLM output safety gates
  ├── retrieval/          -> Azure AI Search hybrid query & score filtering
  ├── rag/ & prompts/     -> Token-budgeted context packing & Azure OpenAI chat
  └── ingestion/          -> Blob read, PDF/DOCX/TXT parse, chunk, embed, index
        │
        ├──▶ Azure Blob Storage   (Private HR policy document container)
        ├──▶ Azure AI Search      (Hybrid keyword + vector policy index)
        └──▶ Azure OpenAI         (Chat completion + text embedding deployments)
```

Full architectural diagrams and design specs live in [docs/03_SYSTEM_ARCHITECTURE.md](file:///c:/Users/dhyan/employee_bot/docs/03_SYSTEM_ARCHITECTURE.md) and [docs/06_DATA_FLOW.md](file:///c:/Users/dhyan/employee_bot/docs/06_DATA_FLOW.md).

---

## 4. Technology Stack

| Layer | Technology |
| :--- | :--- |
| **Backend Framework** | Python 3.11+, FastAPI, Pydantic v2, Pydantic Settings, Uvicorn |
| **AI & Retrieval** | Azure OpenAI (`openai` SDK), Azure AI Search (`azure-search-documents`, Hybrid Search) |
| **Document Storage & Parsing** | Azure Blob Storage (`azure-storage-blob`), `pypdf`, `python-docx`, `tiktoken` |
| **Identity & Future Cloud Auth** | `azure-identity` (designed for Microsoft Entra ID & Managed Identity) |
| **Frontend** | HTML5, CSS3, Vanilla JavaScript (no React, Streamlit, or build frameworks) |
| **Quality & Testing** | Pylint (target `>= 9.0/10`), Pytest, `pytest-cov`, `httpx` |

---

## 5. Project Directory Structure

```text
employee_bot/
├── backend/
│   ├── app/
│   │   ├── api/routes/       # FastAPI route handlers (health, chat, documents, feedback)
│   │   ├── config/           # Pydantic environment settings
│   │   ├── core/             # Logging, exceptions, security/RBAC, telemetry hooks
│   │   ├── guardrails/       # Input validation, injection & hallucination/conflict checks
│   │   ├── ingestion/        # Blob reader, extractors, chunker, embedder, search indexer
│   │   ├── models/           # Internal domain models
│   │   ├── prompts/          # Versioned system & refusal prompt templates
│   │   ├── rag/              # RAG pipeline, context builder, Azure OpenAI client
│   │   ├── retrieval/        # Hybrid search query builder & citation mapper
│   │   ├── schemas/          # API request/response Pydantic schemas
│   │   ├── services/         # Application orchestration services
│   │   └── utils/            # Stateless hashing, token counting, text utilities
│   └── tests/
│       ├── unit/             # Offline unit tests with mocked Azure SDKs
│       └── integration/      # FastAPI TestClient & gated RAG evaluation tests
├── frontend/
│   └── assets/{css,js,images}/  # Vanilla HTML5/CSS3/JS chatbot UI (Phase 5)
├── docs/                     # Complete architecture & engineering docs (01–18)
├── sample_documents/         # Synthetic sample HR policy documents for testing
├── scripts/                  # CLI tools (index creation, batch ingestion, RAG eval)
├── .env.example              # Safe environment variable template
├── .gitignore                # Git exclusions for secrets, venvs, caches, logs
├── .pylintrc                 # Pylint static analysis rules
├── pyproject.toml            # Pytest & coverage configuration
├── requirements.txt          # Minimal production dependencies
├── requirements-dev.txt      # Development, testing & linting dependencies
└── LICENSE                   # MIT License
```

Detailed directory contracts are documented in [docs/04_FOLDER_STRUCTURE.md](file:///c:/Users/dhyan/employee_bot/docs/04_FOLDER_STRUCTURE.md).

---

## 6. Prerequisites & Required Azure Services

### Local Prerequisites
- Python **3.11+**
- Git
- An active Microsoft Azure subscription with Azure OpenAI access

### Azure Resources (Provisioned Manually via Azure Portal)
1. **Azure Storage Account** with a **private** Blob container (e.g., `hr-policies`).
2. **Azure AI Search** service supporting vector indexes (verify SKU tier limits in Azure Portal).
3. **Azure OpenAI / Microsoft Foundry** resource with two deployments:
   - A Chat Completion model deployment (e.g., `gpt-4o-mini` or `gpt-4o`).
   - A Text Embedding model deployment (e.g., `text-embedding-3-small`, 1536 dimensions).

See [docs/07_AZURE_INFRASTRUCTURE.md](file:///c:/Users/dhyan/employee_bot/docs/07_AZURE_INFRASTRUCTURE.md) for step-by-step Azure Portal setup instructions.

---

## 7. Environment Configuration Overview

Copy `.env.example` to `.env` and populate your Azure Portal values (never commit `.env`):

- **Azure Storage:** `AZURE_STORAGE_CONNECTION_STRING`, `AZURE_STORAGE_ACCOUNT_NAME`, `AZURE_STORAGE_CONTAINER_NAME`
- **Azure AI Search:** `AZURE_SEARCH_ENDPOINT`, `AZURE_SEARCH_API_KEY`, `AZURE_SEARCH_INDEX_NAME`, `AZURE_SEARCH_API_VERSION`
- **Azure OpenAI:** `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_API_VERSION`, `AZURE_OPENAI_CHAT_DEPLOYMENT`, `AZURE_OPENAI_EMBEDDING_DEPLOYMENT`, `AZURE_OPENAI_EMBEDDING_DIMENSIONS`
- **Security & Tuning:** `HR_ADMIN_API_KEY`, `AUTH_ENABLED`, `RETRIEVAL_TOP_K`, `CHUNK_SIZE_TOKENS`, `CHUNK_OVERLAP_TOKENS`

---

## 8. Installation & Execution Instructions *(For Phase 2+ Implementation)*

> **Note:** Commands below describe the planned developer workflow once Phase 2+ application modules are implemented.

```powershell
# 1. Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install runtime and development dependencies
pip install -r requirements-dev.txt

# 3. Configure environment
Copy-Item .env.example .env
# Edit .env with your manually provisioned Azure endpoints and keys

# 4. Initialize Azure AI Search index & ingest sample policies (Phase 3+)
python scripts/create_search_index.py
python scripts/ingest_documents.py

# 5. Start FastAPI development server from backend/ (Phase 2+)
cd backend
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

---

## 9. Planned API Overview

| Method | Endpoint | Access Role | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/health` | Public | Liveness probe |
| `GET` | `/api/v1/health/ready` | Public | Readiness check for Blob, AI Search, and Azure OpenAI |
| `POST` | `/api/v1/chat` | Employee | Submit HR policy question and receive grounded answer + citations |
| `GET` | `/api/v1/documents` | HR Admin | List indexed policy documents and chunk counts |
| `POST` | `/api/v1/documents/upload` | HR Admin | Upload `.pdf`/`.docx`/`.txt` to Blob Storage and index |
| `POST` | `/api/v1/documents/ingest` | HR Admin | Trigger re-ingestion of new/updated blobs |
| `DELETE` | `/api/v1/documents/{document_id}` | HR Admin | Remove policy blob and its search chunks |
| `POST` | `/api/v1/feedback` | Employee | Submit helpful/not-helpful feedback tied to `request_id` |

Full request/response JSON contracts are in [docs/11_API_SPECIFICATION.md](file:///c:/Users/dhyan/employee_bot/docs/11_API_SPECIFICATION.md).

---

## 10. Testing & Code Quality *(For Phase 2+)*

```powershell
# Run unit & integration tests with coverage (target >= 80%)
pytest --cov=backend/app

# Run Pylint static analysis (target >= 9.0 / 10)
pylint backend/app scripts
```

Standards and evaluation criteria are documented in [docs/13_TESTING_STRATEGY.md](file:///c:/Users/dhyan/employee_bot/docs/13_TESTING_STRATEGY.md) and [docs/14_CODE_QUALITY_STANDARDS.md](file:///c:/Users/dhyan/employee_bot/docs/14_CODE_QUALITY_STANDARDS.md).

---

## 11. Security Considerations

- Private Azure Blob Storage (`PublicAccess = None`)—no direct browser blob URLs or public SAS links.
- Strict separation of MVP `X-Admin-API-Key` protection vs. production **Microsoft Entra ID** RBAC.
- Authorization enforced in Python API dependencies and Azure AI Search OData filters—never solely in LLM prompts.
- Independent pre- and post-generation guardrails against empty/abusive inputs, prompt injection, and ungrounded outputs.

See [docs/12_SECURITY_AND_GUARDRAILS.md](file:///c:/Users/dhyan/employee_bot/docs/12_SECURITY_AND_GUARDRAILS.md).

---

## 12. Implementation Roadmap & Future Enhancements

- **Roadmap:** 6 structured phases tracked in [docs/16_IMPLEMENTATION_ROADMAP.md](file:///c:/Users/dhyan/employee_bot/docs/16_IMPLEMENTATION_ROADMAP.md).
- **Future Enhancements:** Microsoft Entra ID SSO & department-level RBAC, Azure Application Insights observability, OCR via Azure AI Document Intelligence for scanned PDFs, optional Semantic Ranker, persistent feedback storage, and optional Redis caching / MCP adapter.

---

## 13. Documentation Index

1. [01_PROJECT_OVERVIEW.md](file:///c:/Users/dhyan/employee_bot/docs/01_PROJECT_OVERVIEW.md)
2. [02_PROJECT_REQUIREMENTS.md](file:///c:/Users/dhyan/employee_bot/docs/02_PROJECT_REQUIREMENTS.md)
3. [03_SYSTEM_ARCHITECTURE.md](file:///c:/Users/dhyan/employee_bot/docs/03_SYSTEM_ARCHITECTURE.md)
4. [04_FOLDER_STRUCTURE.md](file:///c:/Users/dhyan/employee_bot/docs/04_FOLDER_STRUCTURE.md)
5. [05_COMPONENT_RESPONSIBILITIES.md](file:///c:/Users/dhyan/employee_bot/docs/05_COMPONENT_RESPONSIBILITIES.md)
6. [06_DATA_FLOW.md](file:///c:/Users/dhyan/employee_bot/docs/06_DATA_FLOW.md)
7. [07_AZURE_INFRASTRUCTURE.md](file:///c:/Users/dhyan/employee_bot/docs/07_AZURE_INFRASTRUCTURE.md)
8. [08_DOCUMENT_INGESTION_PIPELINE.md](file:///c:/Users/dhyan/employee_bot/docs/08_DOCUMENT_INGESTION_PIPELINE.md)
9. [09_RAG_RETRIEVAL_DESIGN.md](file:///c:/Users/dhyan/employee_bot/docs/09_RAG_RETRIEVAL_DESIGN.md)
10. [10_LLM_AND_PROMPT_DESIGN.md](file:///c:/Users/dhyan/employee_bot/docs/10_LLM_AND_PROMPT_DESIGN.md)
11. [11_API_SPECIFICATION.md](file:///c:/Users/dhyan/employee_bot/docs/11_API_SPECIFICATION.md)
12. [12_SECURITY_AND_GUARDRAILS.md](file:///c:/Users/dhyan/employee_bot/docs/12_SECURITY_AND_GUARDRAILS.md)
13. [13_TESTING_STRATEGY.md](file:///c:/Users/dhyan/employee_bot/docs/13_TESTING_STRATEGY.md)
14. [14_CODE_QUALITY_STANDARDS.md](file:///c:/Users/dhyan/employee_bot/docs/14_CODE_QUALITY_STANDARDS.md)
15. [15_DEPLOYMENT_STRATEGY.md](file:///c:/Users/dhyan/employee_bot/docs/15_DEPLOYMENT_STRATEGY.md)
16. [16_IMPLEMENTATION_ROADMAP.md](file:///c:/Users/dhyan/employee_bot/docs/16_IMPLEMENTATION_ROADMAP.md)
17. [17_ARCHITECTURAL_DECISIONS.md](file:///c:/Users/dhyan/employee_bot/docs/17_ARCHITECTURAL_DECISIONS.md)
18. [18_GLOSSARY.md](file:///c:/Users/dhyan/employee_bot/docs/18_GLOSSARY.md)
