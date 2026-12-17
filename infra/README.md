# Infrastructure as Code (Azure Bicep)

This directory codifies the entire **Employee Policy AI Assistant** Azure architecture (Stages 1–5) as reproducible **Azure Bicep** modules:

- `main.bicep` — Top-level orchestrator scoped to a Resource Group (`rg-kodify-rag` or a fresh environment).
- `modules/observability.bicep` — Log Analytics Workspace + Workspace-based Application Insights.
- `modules/ai-data.bicep` — Private Azure Blob Storage (`hr-policies`), Azure AI Search (hybrid + RBAC `aadOrApiKey`), and Azure OpenAI chat + embedding deployments.
- `modules/compute.bicep` — Linux App Service Plan + FastAPI Web App (System-Assigned Managed Identity + Key Vault references) + Azure Static Web App.
- `modules/keyvault.bicep` — Azure Key Vault (RBAC-enabled, soft-delete) storing secrets safely as Secret URIs.
- `modules/rbac.bicep` — Least-privilege Entra ID RBAC (`Storage Blob Data Contributor`, `Search Index Data Reader`, `Search Index Data Contributor`, `Search Service Contributor`, `Cognitive Services OpenAI User`, `Key Vault Secrets User`).
- `modules/eventgrid.bicep` — Optional Event Grid System Topic + BlobCreated/BlobDeleted Webhook Subscription.

## Validate & Preview Safely (Azure Portal Cloud Shell)

1. Open **Azure Portal → Cloud Shell (`>_`)** and clone/pull this repository.
2. Run a read-only dry run (`what-if`) without modifying live resources:

```bash
az bicep build --file infra/main.bicep

az deployment group what-if \
  --resource-group rg-kodify-rag \
  --template-file infra/main.bicep \
  --parameters \
    location="polandcentral" \
    openAiLocation="polandcentral" \
    computeLocation="indiasouthcentral" \
    staticWebAppLocation="eastasia" \
    searchSku="basic" \
    eventGridWebhookToken="preview-only-token"
```

> **Note:** Keep `enableEventGridSubscription=false` during initial infrastructure creation until the Python backend code is deployed, then re-run with `enableEventGridSubscription=true` once `/api/v1/documents/events/blob-created` is live so the Event Grid validation handshake succeeds.
