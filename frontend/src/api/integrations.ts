import { apiRequest } from './client'

export type McpTokenStatus = 'active' | 'expired' | 'revoked'

export interface McpTokenSummary {
  id: string
  token_hint: string
  created_at: string
  expires_at: string
  revoked_at: string | null
  status: McpTokenStatus
}

export interface McpIntegration {
  server_url: string
  authentication: 'oauth2_authorization_code_pkce' | 'bearer_header'
  one_click_supported: boolean
  tokens: McpTokenSummary[]
}

export interface OAuthConsent {
  request_id: string
  client_name: string
  redirect_origin: string
  account_email: string | null
  scopes: string[]
  expires_at: string
}

export interface ConnectedApplication {
  client_id: string
  client_name: string
  scopes: string[]
  connected_at: string
  last_activity_at: string | null
  revoked: boolean
  status: 'active' | 'revoked' | 'pending' | 'inactive'
}

export interface McpTokenCreated extends McpTokenSummary {
  token: string
}

export const fetchMcpIntegration = () => apiRequest<McpIntegration>('/api/integrations/mcp/tokens')

export const createMcpToken = (expiresInDays: number) =>
  apiRequest<McpTokenCreated>('/api/integrations/mcp/tokens', {
    method: 'POST',
    body: { expires_in_days: expiresInDays },
  })

export const revokeMcpToken = (tokenId: string) =>
  apiRequest<McpTokenSummary>(`/api/integrations/mcp/tokens/${encodeURIComponent(tokenId)}`, {
    method: 'DELETE',
  })

export const fetchOAuthConsent = (requestId: string, signal?: AbortSignal) =>
  apiRequest<OAuthConsent>(`/api/oauth/consent/${encodeURIComponent(requestId)}`, { signal })

export const approveOAuthConsent = (requestId: string) =>
  apiRequest<{ redirect_url: string }>(
    `/api/oauth/consent/${encodeURIComponent(requestId)}/approve`,
    {
      method: 'POST',
    },
  )

export const denyOAuthConsent = (requestId: string) =>
  apiRequest<{ redirect_url: string }>(`/api/oauth/consent/${encodeURIComponent(requestId)}/deny`, {
    method: 'POST',
  })

export const fetchConnectedApplications = (signal?: AbortSignal) =>
  apiRequest<ConnectedApplication[]>('/api/oauth/apps', { signal })

export const revokeConnectedApplication = (clientId: string) =>
  apiRequest<void>(`/api/oauth/apps/${encodeURIComponent(clientId)}`, { method: 'DELETE' })
