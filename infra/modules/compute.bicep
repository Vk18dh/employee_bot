@description('Azure region for App Service Plan and Backend Web App.')
param location string

@description('Azure region for Static Web App (East US 2, West Europe, East Asia, etc.).')
param staticWebAppLocation string

@description('App Service Plan name.')
param appServicePlanName string

@allowed([
  'F1'
  'B1'
])
@description('App Service Plan SKU (F1 Free or B1 Basic).')
param appServiceSku string = 'F1'

@description('Globally unique Linux Web App name.')
param backendAppName string

@description('Static Web App name.')
param staticWebAppName string

@description('Existing Application Insights resource name.')
param appInsightsName string

@description('Azure Storage Account name for Managed Identity blob access.')
param storageAccountName string

@description('Private Blob container name.')
param storageContainerName string

@description('Azure AI Search endpoint URL.')
param searchEndpoint string

@description('Azure AI Search index name.')
param searchIndexName string = 'hr-policies-index'

@description('Azure OpenAI endpoint URL.')
param openAiEndpoint string

@description('Azure OpenAI chat deployment name.')
param chatDeploymentName string

@description('Azure OpenAI embedding deployment name.')
param embeddingDeploymentName string

@description('Enable Microsoft Entra ID user JWT authentication.')
param authEnabled bool = true

@description('Microsoft Entra ID tenant ID.')
param entraTenantId string = ''

@description('Microsoft Entra ID application (client) ID.')
param entraClientId string = ''

@description('Microsoft Entra ID API audience URI.')
param entraAudience string = ''

@description('Key Vault Secret URI for the Event Grid webhook token.')
param eventGridSecretUri string

resource appInsights 'Microsoft.Insights/components@2020-02-02' existing = {
  name: appInsightsName
}

resource appServicePlan 'Microsoft.Web/serverfarms@2023-12-01' = {
  name: appServicePlanName
  location: location
  kind: 'linux'
  sku: {
    name: appServiceSku
  }
  properties: {
    reserved: true
  }
}

resource staticWebApp 'Microsoft.Web/staticSites@2023-12-01' = {
  name: staticWebAppName
  location: staticWebAppLocation
  sku: {
    name: 'Free'
    tier: 'Free'
  }
  properties: {}
}

resource backendApp 'Microsoft.Web/sites@2023-12-01' = {
  name: backendAppName
  location: location
  kind: 'app,linux'
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    serverFarmId: appServicePlan.id
    httpsOnly: true
    siteConfig: {
      linuxFxVersion: 'PYTHON|3.11'
      appCommandLine: 'python -m uvicorn main:app --app-dir backend --host 0.0.0.0 --port 8000'
      ftpsState: 'Disabled'
      minTlsVersion: '1.2'
      appSettings: [
        { name: 'APP_ENV', value: 'production' }
        { name: 'SCM_DO_BUILD_DURING_DEPLOYMENT', value: 'false' }
        { name: 'PYTHONPATH', value: '/home/site/wwwroot/__oryx_packages__:/home/site/wwwroot/backend' }
        { name: 'AZURE_USE_MANAGED_IDENTITY', value: 'true' }
        { name: 'AZURE_STORAGE_ACCOUNT_NAME', value: storageAccountName }
        { name: 'AZURE_STORAGE_CONTAINER_NAME', value: storageContainerName }
        { name: 'AZURE_SEARCH_ENDPOINT', value: searchEndpoint }
        { name: 'AZURE_SEARCH_INDEX_NAME', value: searchIndexName }
        { name: 'AZURE_OPENAI_ENDPOINT', value: openAiEndpoint }
        { name: 'AZURE_OPENAI_API_VERSION', value: '2024-10-21' }
        { name: 'AZURE_OPENAI_CHAT_DEPLOYMENT', value: chatDeploymentName }
        { name: 'AZURE_OPENAI_EMBEDDING_DEPLOYMENT', value: embeddingDeploymentName }
        { name: 'AUTH_ENABLED', value: authEnabled ? 'true' : 'false' }
        { name: 'ENTRA_TENANT_ID', value: entraTenantId }
        { name: 'ENTRA_CLIENT_ID', value: entraClientId }
        { name: 'ENTRA_AUDIENCE', value: entraAudience }
        { name: 'ALLOWED_ORIGINS', value: 'https://${staticWebApp.properties.defaultHostname}' }
        { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: appInsights.properties.ConnectionString }
        { name: 'EVENT_GRID_WEBHOOK_TOKEN', value: '@Microsoft.KeyVault(SecretUri=${eventGridSecretUri})' }
      ]
    }
  }
}

output backendAppId string = backendApp.id
output backendHostName string = backendApp.properties.defaultHostName
output backendPrincipalId string = backendApp.identity.principalId
output staticWebAppHostName string = staticWebApp.properties.defaultHostname
