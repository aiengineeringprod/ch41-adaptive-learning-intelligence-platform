// Azure deployment blueprint for the Adaptive Learning Intelligence Platform (Chapter 41 companion).
// Scope: resource group. Validated with `bicep build` only. NOT deployed; no Azure resources were created.
//
// Resources:
//   - User-assigned managed identity shared by the Container Apps; it reads secrets from Key Vault
//     (RBAC role "Key Vault Secrets User"). No secret values and no listKeys() results are written here.
//   - Key Vault (RBAC, purge protection) holding database-url, jwt-secret, azure-openai-key.
//   - Log Analytics + Container Apps environment (azure-monitor log destination, no shared key).
//   - PostgreSQL Flexible Server 16: pgvector allow-listed, TLS required, diagnostic settings.
//   - Azure OpenAI account + text-embedding-3-small deployment (embeddings only).
//   - API, MCP and web Container Apps with liveness probes.
//
// Production settings applied to the API: AUTH_MODE=oidc, FEATURE_OIDC_JWKS=true, dev tokens off,
// docs and metrics off, FEATURE_REQUIRE_DB_TLS=true, FEATURE_RLS=true, Azure embeddings on.
// The application refuses to start if these are inconsistent (core/guards.py).

@description('Short environment name, used in resource names.')
@minLength(2)
@maxLength(10)
param envName string = 'alip-dev'

param location string = resourceGroup().location

@description('Container images, e.g. myregistry.azurecr.io/alip-api:0.1.0. Supplied at deploy time.')
param apiImage string
param mcpImage string
param webImage string

@description('OIDC issuer (must match the iss claim of production tokens).')
param oidcIssuer string

@description('OIDC JWKS URL of the identity provider (RS256 signing keys).')
param oidcJwksUrl string

@description('PostgreSQL administrator login.')
param dbAdminLogin string = 'alipadmin'

@secure()
@description('PostgreSQL administrator password. Pass as a Key Vault reference in the parameters file; never commit.')
param dbAdminPassword string

@description('Embedding model deployment name (Azure OpenAI).')
param embeddingDeployment string = 'text-embedding-3-small'

@allowed(['production', 'staging'])
param appEnv string = 'production'

var suffix = uniqueString(resourceGroup().id)
var acaEnvName = '${envName}-aca-${suffix}'
var pgName = '${envName}-pg-${suffix}'
var aoaiName = '${envName}-aoai-${suffix}'
var kvName = take('${envName}kv${suffix}', 24)
var logName = '${envName}-log-${suffix}'
var identityName = '${envName}-id-${suffix}'
// Built-in role "Key Vault Secrets User"
var kvSecretsUserRoleId = '4633458b-17de-408a-b874-0445c86b69e6'

resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: identityName
  location: location
}

resource log 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: logName
  location: location
  properties: { sku: { name: 'PerGB2018' }, retentionInDays: 30 }
}

resource kv 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: kvName
  location: location
  properties: {
    tenantId: subscription().tenantId
    sku: { family: 'A', name: 'standard' }
    enableRbacAuthorization: true
    enableSoftDelete: true
    softDeleteRetentionInDays: 90
    enablePurgeProtection: true
  }
}

// The identity may read secrets, nothing else.
resource kvSecretsUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(kv.id, identity.id, kvSecretsUserRoleId)
  scope: kv
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', kvSecretsUserRoleId)
  }
}

resource aca 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: acaEnvName
  location: location
  properties: {
    appLogsConfiguration: { destination: 'azure-monitor' }
  }
}

resource pg 'Microsoft.DBforPostgreSQL/flexibleServers@2024-08-01' = {
  name: pgName
  location: location
  sku: { name: 'Standard_B2s', tier: 'Burstable' }
  properties: {
    version: '16'
    administratorLogin: dbAdminLogin
    administratorLoginPassword: dbAdminPassword
    storage: { storageSizeGB: 32 }
    backup: { backupRetentionDays: 7, geoRedundantBackup: 'Disabled' }
    highAvailability: { mode: 'Disabled' }
  }
}

// pgvector must be allow-listed at the server level before CREATE EXTENSION vector runs.
resource pgExtensions 'Microsoft.DBforPostgreSQL/flexibleServers/configurations@2024-08-01' = {
  parent: pg
  name: 'azure.extensions'
  properties: { value: 'VECTOR', source: 'user-override' }
}

// TLS is enforced at the server; clients must also use ssl=require (checked by the app at startup).
resource pgTls 'Microsoft.DBforPostgreSQL/flexibleServers/configurations@2024-08-01' = {
  parent: pg
  name: 'require_secure_transport'
  properties: { value: 'ON', source: 'user-override' }
}

resource pgDb 'Microsoft.DBforPostgreSQL/flexibleServers/databases@2024-08-01' = {
  parent: pg
  name: 'adaptive_learning'
  properties: { charset: 'UTF8', collation: 'en_US.utf8' }
}

// Diagnostic settings: all PostgreSQL logs to the workspace.
resource pgDiagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: '${pgName}-diag'
  scope: pg
  properties: {
    workspaceId: log.id
    logs: [ { categoryGroup: 'allLogs', enabled: true } ]
    metrics: [ { category: 'AllMetrics', enabled: true } ]
  }
}

resource aoai 'Microsoft.CognitiveServices/accounts@2024-10-01' = {
  name: aoaiName
  location: location
  kind: 'OpenAI'
  sku: { name: 'S0' }
  properties: { customSubDomainName: aoaiName, publicNetworkAccess: 'Enabled' }
}

resource embedding 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = {
  parent: aoai
  name: embeddingDeployment
  sku: { name: 'Standard', capacity: 10 }
  properties: {
    model: { format: 'OpenAI', name: 'text-embedding-3-small', version: '1' }
  }
}

// Secret VALUES are not in this file. Operators create database-url, jwt-secret and azure-openai-key
// in the vault; the apps reference them by URL and the managed identity.
var kvBase = 'https://${kv.name}${environment().suffixes.keyvaultDns}/secrets/'

var commonEnv = [
  { name: 'APP_ENV', value: appEnv }
  { name: 'AUTH_MODE', value: 'oidc' }
  { name: 'DEV_TOKEN_ENABLED', value: 'false' }
  { name: 'OIDC_ISSUER', value: oidcIssuer }
  { name: 'OIDC_JWKS_URL', value: oidcJwksUrl }
  { name: 'FEATURE_OIDC_JWKS', value: 'true' }
  { name: 'FEATURE_REQUIRE_DB_TLS', value: 'true' }
  { name: 'FEATURE_RLS', value: 'true' }
  { name: 'FEATURE_API_DOCS', value: 'false' }
  { name: 'FEATURE_METRICS_ENDPOINT', value: 'false' }
  { name: 'FEATURE_AZURE_OPENAI_EMBEDDINGS', value: 'true' }
  { name: 'EMBEDDING_PROVIDER', value: 'azure_openai' }
  { name: 'AZURE_OPENAI_ENDPOINT', value: aoai.properties.endpoint }
  { name: 'AZURE_OPENAI_EMBEDDING_DEPLOYMENT', value: embeddingDeployment }
]

resource apiApp 'Microsoft.App/containerApps@2024-03-01' = {
  name: '${envName}-api'
  location: location
  identity: { type: 'UserAssigned', userAssignedIdentities: { '${identity.id}': {} } }
  dependsOn: [ kvSecretsUser ]
  properties: {
    managedEnvironmentId: aca.id
    configuration: {
      ingress: { external: true, targetPort: 8000 }
      secrets: [
        { name: 'database-url', keyVaultUrl: '${kvBase}database-url', identity: identity.id }
        { name: 'jwt-secret', keyVaultUrl: '${kvBase}jwt-secret', identity: identity.id }
        { name: 'azure-openai-key', keyVaultUrl: '${kvBase}azure-openai-key', identity: identity.id }
      ]
    }
    template: {
      containers: [
        {
          name: 'api'
          image: apiImage
          resources: { cpu: json('0.5'), memory: '1Gi' }
          env: concat(commonEnv, [
            { name: 'DATABASE_URL', secretRef: 'database-url' }
            { name: 'JWT_SECRET', secretRef: 'jwt-secret' }
            { name: 'AZURE_OPENAI_API_KEY', secretRef: 'azure-openai-key' }
          ])
          probes: [
            { type: 'Liveness', httpGet: { path: '/v1/health', port: 8000 }, periodSeconds: 15 }
            { type: 'Readiness', httpGet: { path: '/v1/health', port: 8000 }, periodSeconds: 10 }
          ]
        }
      ]
      scale: { minReplicas: 1, maxReplicas: 3 }
    }
  }
}

resource mcpApp 'Microsoft.App/containerApps@2024-03-01' = {
  name: '${envName}-mcp'
  location: location
  properties: {
    managedEnvironmentId: aca.id
    // Internal only. NOTE: the MCP service has no production identity yet (dev tokens are refused in
    // production). See docs/production-readiness.md before enabling this app.
    configuration: { ingress: { external: false, targetPort: 9000 } }
    template: {
      containers: [
        {
          name: 'mcp'
          image: mcpImage
          resources: { cpu: json('0.25'), memory: '0.5Gi' }
          env: [
            { name: 'API_BASE_URL', value: 'https://${apiApp.properties.configuration.ingress.fqdn}' }
          ]
        }
      ]
      scale: { minReplicas: 1, maxReplicas: 2 }
    }
  }
}

resource webApp 'Microsoft.App/containerApps@2024-03-01' = {
  name: '${envName}-web'
  location: location
  properties: {
    managedEnvironmentId: aca.id
    configuration: { ingress: { external: true, targetPort: 8080 } }
    template: {
      containers: [
        { name: 'web', image: webImage, resources: { cpu: json('0.25'), memory: '0.5Gi' } }
      ]
      scale: { minReplicas: 1, maxReplicas: 2 }
    }
  }
}

output apiUrl string = 'https://${apiApp.properties.configuration.ingress.fqdn}'
output webUrl string = 'https://${webApp.properties.configuration.ingress.fqdn}'
output postgresHost string = pg.properties.fullyQualifiedDomainName
output embeddingEndpoint string = aoai.properties.endpoint
output keyVaultName string = kv.name
output identityClientId string = identity.properties.clientId
