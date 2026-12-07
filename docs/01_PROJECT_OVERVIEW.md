# 01. Project Overview

## 1. Project Introduction

**Employee Policy AI Assistant** is an enterprise-grade, Retrieval-Augmented Generation (RAG) chatbot application built with **Python (FastAPI)**, **Microsoft Azure AI Search**, **Azure Blob Storage**, and **Azure OpenAI**. It enables employees to query official company Human Resources (HR) policies in natural language through a clean, lightweight browser interface and receive accurate, verifiable, source-cited answers.

Unlike generic conversational AI wrappers that rely on pre-trained parametric memory, the Employee Policy AI Assistant strictly grounds every response in authoritative HR policy documents stored in a private Azure Blob Storage container and indexed in Azure AI Search. When policy evidence is missing, ambiguous, or outside the scope of indexed documents, the system explicitly declines to speculate and guides the user toward HR support.

---

## 2. Problem Statement

In growing and distributed organizations, HR policies—such as annual leave quotas, sick leave certification rules, remote work eligibility, public holiday schedules, attendance expectations, benefits enrollment, and resignation notice periods—are scattered across multiple PDF, Word (DOCX), and text documents.

This creates recurring operational challenges:

1. **Slow Information Discovery:** Employees spend excessive time searching shared drives or intranet portals to locate specific policy clauses.
2. **Repeated HR Inquiries:** HR teams spend significant capacity answering repetitive policy questions via email or chat.
3. **Inconsistent Interpretation:** Employees or managers may rely on outdated or informal interpretations rather than the latest approved policy document.
4. **Risk of Generic AI Hallucinations:** Using an ungrounded general-purpose LLM to answer HR questions risks fabricating leave counts, legal obligations, or company procedures—creating compliance and employee-relations liability.

---

## 3. Project Objectives

| Objective ID | Objective | Measurable Outcome |
| :--- | :--- | :--- |
| **OBJ-1** | **Accurate Policy Retrieval** | Retrieve relevant policy passages across PDF, DOCX, and TXT documents using hybrid (keyword + vector) search. |
| **OBJ-2** | **Strict Context Grounding** | Generate answers solely from retrieved policy chunks and refuse unsupported queries without fabrication. |
| **OBJ-3** | **Verifiable Citations** | Attach document name, section/title metadata, and page number (where applicable) to every factual claim. |
| **OBJ-4** | **Modular Enterprise Design** | Enforce clean separation between API, services, RAG orchestration, retrieval, ingestion, guardrails, and prompts. |
| **OBJ-5** | **Security & Future Readiness** | Keep Blob Storage private, protect against prompt injection, and structure interfaces for future Microsoft Entra ID RBAC and Azure Application Insights integration. |
| **OBJ-6** | **Minimalist MVP Footprint** | Deliver a lean MVP using FastAPI, vanilla HTML/CSS/JS, and official Azure SDKs without unnecessary frameworks or databases. |

---

## 4. Target Users

### 4.1 Primary Users: Employees
- Full-time, part-time, and remote staff seeking immediate answers to HR policy questions (e.g., *"How many annual leaves are available?"*, *"What is the resignation notice period?"*).
- Require fast, readable responses with clickable or clear document references and zero technical friction.

### 4.2 Administrative Users: HR Administrators
- HR Operations / People Team members responsible for maintaining official HR policy documents, uploading updated policies, triggering document ingestion/re-indexing, and reviewing flagged unsupported questions or user feedback.
- In the MVP, administrative actions are separated behind an API key boundary; in production, they map to the `HR Administrator` role in Microsoft Entra ID.

### 4.3 Engineering & Operations Maintainers
- Backend/AI engineers responsible for tuning retrieval thresholds, monitoring latency and token usage, maintaining Pylint quality gates, and deploying to Azure.

---

## 5. Core Features

1. **Natural-Language HR Policy Q&A:** Conversational browser UI supporting multi-turn client-side context while keeping retrieval grounded in policy documents.
2. **Hybrid Search Retrieval:** Combines BM25 keyword search (exact policy terms like `Form-16`, `Bereavement Leave`, `Notice Period`) with dense vector similarity search in Azure AI Search.
3. **Multi-Format Document Ingestion:** Supports `.pdf`, `.docx`, and `.txt` policy files from private Azure Blob Storage, preserving page numbers and document metadata.
4. **Independent Guardrail Layer:** Pre-generation validation (empty query, length limits, prompt injection detection, HR domain relevance) and post-generation verification (grounding check, citation presence, conflict disclosure).
5. **Source Citations:** Every answer surfaces the source document filename, page number(s), and excerpt/relevance reference.
6. **Structured Feedback & Health Endpoints:** Lightweight endpoints for system readiness checks and collecting employee answer-quality feedback.

---

## 6. Project Scope

### 6.1 In-Scope for MVP (Phase 1–2)
- Browser-based chat UI built strictly with **HTML5, CSS3, and Vanilla JavaScript**.
- **FastAPI** REST backend with Pydantic v2 validation and dependency injection.
- Private **Azure Blob Storage** integration for storing source HR documents.
- Python-managed document ingestion pipeline (extraction, chunking, metadata tagging, embedding generation, Azure AI Search indexing, and re-indexing).
- **Azure AI Search** hybrid retrieval (keyword + vector + metadata filtering).
- **Azure OpenAI** chat completions and text embeddings via official Python SDK.
- Independent guardrail pipeline and controlled system prompts.
- Structured JSON/key-value logging, explicit exception handling, Pytest test suite, and Pylint static analysis (>= 9.0/10 target).

### 6.2 Out-of-Scope for MVP (Explicit MVP Boundaries)
- **No frontend frameworks** (no React, Angular, Vue, or Streamlit).
- **No orchestration wrappers** (no LangChain or LlamaIndex).
- **No external databases or caches** (no PostgreSQL, Cosmos DB, SQLite persistence, or Redis) in the MVP—client conversation state lives in browser memory/sessionStorage, and policy content/metadata live in Azure Blob Storage and Azure AI Search.
- **No mandatory MCP server framework** in the MVP (architecture remains modular for optional future MCP exposure).
- **No live Microsoft Entra ID SSO login flow** in the MVP (authentication boundary and `UserContext` abstraction are designed now; Entra ID JWT validation is deferred to a post-MVP phase).
- **No automated HRIS actions** (e.g., submitting a leave request in Workday/SAP—the assistant is read-only advisory).

---

## 7. Future Enhancements (Post-MVP Roadmap)

1. **Microsoft Entra ID Authentication & RBAC:** JWT validation, department/location-aware document filtering (e.g., India vs. US leave policies), and Entra group-based HR Admin controls.
2. **Azure Application Insights & OpenTelemetry:** End-to-end distributed tracing, token cost dashboards, and latency alerts.
3. **Feedback & Audit Persistence:** Optional Azure Cosmos DB or Azure Table Storage integration once persistent feedback analytics and compliance audit trails are formally required.
4. **Automated Blob Event Triggers:** Event Grid / Azure Function trigger or scheduled Azure AI Search indexer evaluation for zero-touch re-indexing on blob upload.
5. **Semantic Ranker & Query Rewriting:** Enabling Azure AI Search Semantic Ranker (tier-dependent) and conversation-aware standalone query rewriting.
6. **Optional Redis Caching & MCP Tool Exposure:** Response/embedding caching for high-volume queries and optional Model Context Protocol (MCP) server adapter for internal developer/HR tools.
