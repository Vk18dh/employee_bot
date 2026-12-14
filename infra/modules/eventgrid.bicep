@description('Azure region matching the Storage Account.')
param location string

@description('Storage Account resource name.')
param storageAccountName string

@description('Private Blob container monitored for HR policy changes.')
param containerName string = 'hr-policies'

@description('Event Grid System Topic name.')
param systemTopicName string

@description('Event Grid subscription name.')
param eventSubscriptionName string = 'hr-policies-auto-index'

@description('Default hostname of the deployed FastAPI backend Web App.')
param backendHostName string

@secure()
@description('Shared webhook token appended to the Event Grid notification URL.')
param eventGridWebhookToken string

resource storageAccount 'Microsoft.Storage/storageAccounts@2023-05-01' existing = {
  name: storageAccountName
}

resource storageSystemTopic 'Microsoft.EventGrid/systemTopics@2023-12-15-preview' = {
  name: systemTopicName
  location: location
  properties: {
    source: storageAccount.id
    topicType: 'Microsoft.Storage.StorageAccounts'
  }
}

resource autoIndexSubscription 'Microsoft.EventGrid/systemTopics/eventSubscriptions@2023-12-15-preview' = {
  parent: storageSystemTopic
  name: eventSubscriptionName
  properties: {
    eventDeliverySchema: 'EventGridSchema'
    destination: {
      endpointType: 'WebHook'
      properties: {
        endpointUrl: 'https://${backendHostName}/api/v1/documents/events/blob-created?token=${eventGridWebhookToken}'
      }
    }
    filter: {
      includedEventTypes: [
        'Microsoft.Storage.BlobCreated'
        'Microsoft.Storage.BlobDeleted'
      ]
      subjectBeginsWith: '/blobServices/default/containers/${containerName}/blobs/'
    }
  }
}

output systemTopicId string = storageSystemTopic.id
