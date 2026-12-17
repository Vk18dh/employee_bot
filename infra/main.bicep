targetScope = 'resourceGroup'

@description('Primary Azure region for Storage, AI Search, App Service, and Observability.')
param location string = resourceGroup().location

@description('Azure region for Azure OpenAI / Microsoft Foundry.')
param openAiLocation string = location

@description('Azure region for Linux App Service Plan and Backend Web App.')
param computeLocation string = location

@description('Azure region for Azure Static Web Apps (e.g., eastus2, westus2, westeurope, eastasia).')
param staticWebAppLocation string = 'eastus2'

@description('Short project prefix used when deriving default resource names.')
@minLength(3)
@maxLength(12)
param projectPrefix string = 'hrpolicy'

@description('Globally unique Storage Account name (lowercase alphanumeric, 3-24 chars).')
@minLength(3)
@maxLength(24)
param storageAccountName string = take('stor${toLower(projectPrefix)}${uniqueString(resourceGroup().id)}', 24)

@description('Private Blob container name for HR policy documents.')
param containerName string = 'hr-policies'

@description('Azure AI Search service name.')
param searchServiceName string = '${projectPrefix}-search-${uniqueString(resourceGroup().id)}'

@allowed([
  'free'
  'basic'
])
@description('Azure AI Search tier.')
param searchSku string = 'free'

@description('Azure OpenAI resource name.')
param openAiAccountName string = '${projectPrefix}-openai-${uniqueString(resourceGroup().id)}'

@description('Azure OpenAI chat deployment name.')
param chatDeploymentName string = 'gpt-4.1-mini'

@description('Azure OpenAI chat model name.')
param chatModelName string = 'gpt-4.1-mini'

@description('Azure OpenAI chat model version.')
param chatModelVersion string = '2025-04-14'

@description('Azure OpenAI embedding deployment name.')
param embeddingDeploymentName string = 'text-embedding-3-small'

@allowed([
  'Standard'
  'GlobalStandard'
  'DataZoneStandard'
])
@description('Azure OpenAI deployment SKU.')
param openAiDeploymentSku string = 'GlobalStandard'

@description('Linux App Service Plan name.')
param appServicePlanName string = '${projectPrefix}-asp'

@allowed([
  'F1'
  'B1'
])
@description('App Service Plan SKU (F1 Free or B1 Basic).')
param appServiceSku string = 'F1'

@description('Globally unique backend App Service name.')
param backendAppName string = '${projectPrefix}-api-${uniqueString(resourceGroup().id)}'

@description('Static Web App name.')
param staticWebAppName string = '${projectPrefix}-frontend-${uniqueString(resourceGroup().id)}'

@description('Globally unique Azure Key Vault name (3-24 chars, alphanumeric and hyphens).')
@minLength(3)
@maxLength(24)
param keyVaultName string = take('kv-${toLower(projectPrefix)}-${uniqueString(resourceGroup().id)}', 24)

@description('Enable Microsoft Entra ID JWT validation.')
param authEnabled bool = true

@description('Microsoft Entra ID tenant ID.')
param entraTenantId string = ''

@description('Microsoft Entra ID application (client) ID.')
param entraClientId string = ''

@description('Microsoft Entra ID API audience URI.')
param entraAudience string = ''

@secure()
@description('Shared webhook secret token protecting Event Grid Blob sync.')
param eventGridWebhookToken string

@description('Deploy Event Grid System Topic + Subscription (enable after backend app code is deployed).')
param enableEventGridSubscription bool = false

module observability './modules/observability.bicep' = {
  name: 'observability-deployment'
  params: {
    location: location
    workspaceName: '${projectPrefix}-law-${uniqueString(resourceGroup().id)}'
    appInsightsName: '${projectPrefix}-ai-${uniqueString(resourceGroup().id)}'
  }
}

module aiData './modules/ai-data.bicep' = {
  name: 'ai-data-deployment'
  params: {
    location: location
    openAiLocation: openAiLocation
    storageAccountName: storageAccountName
    containerName: containerName
    searchServiceName: searchServiceName
    searchSku: searchSku
    openAiAccountName: openAiAccountName
    chatDeploymentName: chatDeploymentName
    chatModelName: chatModelName
    chatModelVersion: chatModelVersion
    embeddingDeploymentName: embeddingDeploymentName
    openAiDeploymentSku: openAiDeploymentSku
  }
}

module keyVault './modules/keyvault.bicep' = {
  name: 'keyvault-deployment'
  params: {
    location: location
    keyVaultName: keyVaultName
    eventGridWebhookToken: eventGridWebhookToken
  }
}

module compute './modules/compute.bicep' = {
  name: 'compute-deployment'
  params: {
    location: computeLocation
    staticWebAppLocation: staticWebAppLocation
    appServicePlanName: appServicePlanName
    appServiceSku: appServiceSku
    backendAppName: backendAppName
    staticWebAppName: staticWebAppName
    appInsightsName: observability.outputs.appInsightsName
    storageAccountName: aiData.outputs.storageAccountName
    storageContainerName: containerName
    searchEndpoint: aiData.outputs.searchEndpoint
    openAiEndpoint: aiData.outputs.openAiEndpoint
    chatDeploymentName: chatDeploymentName
    embeddingDeploymentName: embeddingDeploymentName
    authEnabled: authEnabled
    entraTenantId: entraTenantId
    entraClientId: entraClientId
    entraAudience: entraAudience
    eventGridSecretUri: keyVault.outputs.eventGridSecretUri
  }
}

module rbac './modules/rbac.bicep' = {
  name: 'rbac-deployment'
  params: {
    principalId: compute.outputs.backendPrincipalId
    storageAccountName: aiData.outputs.storageAccountName
    searchServiceName: aiData.outputs.searchServiceName
    openAiAccountName: aiData.outputs.openAiAccountName
    keyVaultName: keyVault.outputs.keyVaultName
  }
}

module eventGrid './modules/eventgrid.bicep' = if (enableEventGridSubscription) {
  name: 'eventgrid-deployment'
  dependsOn: [
    rbac
  ]
  params: {
    location: location
    storageAccountName: aiData.outputs.storageAccountName
    containerName: containerName
    systemTopicName: '${projectPrefix}-storage-events'
    #disable-next-line use-secure-value-for-secure-inputs
    webhookEndpointUrl: 'https://${compute.outputs.backendHostName}/api/v1/documents/events/blob-created?token=${eventGridWebhookToken}'
  }
}

output backendUrl string = 'https://${compute.outputs.backendHostName}'
output frontendUrl string = 'https://${compute.outputs.staticWebAppHostName}'
output storageAccountName string = aiData.outputs.storageAccountName
output searchEndpoint string = aiData.outputs.searchEndpoint
output openAiEndpoint string = aiData.outputs.openAiEndpoint
output keyVaultName string = keyVault.outputs.keyVaultName
