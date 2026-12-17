# Stage 8: Azure DevOps Enterprise CI/CD Guide

This repository ships with [`azure-pipelines.yml`](../azure-pipelines.yml), an enterprise 3-stage **Azure Pipelines** workflow (`QualityGate -> BuildPackage -> DeployProduction`) designed to complement the active GitHub Actions workflows without triggering duplicate deployments.

## Concepts Covered (`AZ-400`)
1. **Multi-Stage Pipelines:** Separates `QualityGate` (Pytest + Pylint + Bicep lint), `BuildPackage` (artifact creation), and `DeployProduction`.
2. **Test & Coverage Publishing:** Exports JUnit XML and Cobertura coverage reports straight into Azure DevOps **Tests** and **Code Coverage** tabs.
3. **Workload Identity Federation (OIDC):** Connects Azure DevOps to `rg-kodify-rag` with zero stored Service Principal client secrets.
4. **Key Vault Variable Groups:** Links `Library -> Variable groups` directly to Azure Key Vault secrets (`event-grid-webhook-token`).
5. **Production Environment Approval Gate:** Requires an explicit human **Approve** click in Azure DevOps before `DeployProduction` starts.

## Setup Checklist (`https://dev.azure.com`)
1. Create an Azure DevOps organization and project (free for up to 5 users).
2. Open **Project Settings → Service connections → New service connection → Azure Resource Manager**:
   - Choose **App registration (automatic)** with **Workload Identity federation (OIDC)**.
   - Scope to subscription **Azure for Students** and resource group **`rg-kodify-rag`**.
   - Name it **`azure-rg-kodify-rag-oidc`**.
3. *(Optional Key Vault sync)* Open **Pipelines → Library → + Variable group**, toggle **Link secrets from an Azure key vault as variables**, and select your Key Vault.
4. Open **Pipelines → Environments → New environment**:
   - Name it **`production`** (Resource: None).
   - Click **`⋮` → Approvals and checks → Approvals** and add your account as a required approver.
5. Open **Pipelines → New pipeline → GitHub (`Vk18dh/employee_bot`) → Existing Azure Pipelines YAML file** → select `/azure-pipelines.yml`.
6. *(New free org note)* Brand-new Azure DevOps organizations start with `0` Microsoft-hosted parallel jobs until you submit Microsoft's free parallelism request form (`https://aka.ms/azpipelines-parallelism-request`), or you can register a local self-hosted agent under **Project Settings → Agent pools → Default**.
