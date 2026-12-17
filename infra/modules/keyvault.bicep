@description('Azure region for Azure Key Vault.')
param location string

@description('Globally unique Key Vault name (3-24 chars, alphanumeric and hyphens).')
@minLength(3)
@maxLength(24)
param keyVaultName string

@secure()
@description('Shared secret token protecting Event Grid Blob sync webhook.')
param eventGridWebhookToken string

resource keyVault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: keyVaultName
  location: location
  properties: {
    tenantId: subscription().tenantId
    sku: {
      family: 'A'
      name: 'standard'
    }
    enableRbacAuthorization: true
    enableSoftDelete: true
    softDeleteRetentionInDays: 7
    publicNetworkAccess: 'Enabled'
  }
}

resource eventGridSecret 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: keyVault
  name: 'event-grid-webhook-token'
  properties: {
    value: eventGridWebhookToken
  }
}

output keyVaultName string = keyVault.name
output keyVaultUri string = keyVault.properties.vaultUri
output eventGridSecretUri string = eventGridSecret.properties.secretUri
