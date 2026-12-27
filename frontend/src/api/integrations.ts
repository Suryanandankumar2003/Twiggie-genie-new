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
  authentication: 'bearer_header'
  one_click_supported: boolean
  tokens: McpTokenSummary[]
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
