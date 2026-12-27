import ContentCopyIcon from '@mui/icons-material/ContentCopyOutlined'
import HubIcon from '@mui/icons-material/HubOutlined'
import RefreshIcon from '@mui/icons-material/RefreshOutlined'
import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Chip from '@mui/material/Chip'
import Divider from '@mui/material/Divider'
import MenuItem from '@mui/material/MenuItem'
import Paper from '@mui/material/Paper'
import Select from '@mui/material/Select'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { useMemo, useState } from 'react'

import {
  createMcpToken,
  fetchConnectedApplications,
  fetchMcpIntegration,
  revokeConnectedApplication,
  revokeMcpToken,
  type McpIntegration,
  type McpTokenCreated,
  type McpTokenSummary,
} from '../api/integrations'
import PageHeader from '../components/PageHeader'
import { useNotify } from '../context/notifications'
import { useResource } from '../hooks/useResource'
import { errorMessage } from '../utils/errors'

const CLIENTS = [
  {
    name: 'ChatGPT',
    note: 'ChatGPT Business or Enterprise/Edu: add a custom MCP server and choose OAuth authentication.',
    config: (url: string) =>
      `MCP URL: ${url}\nAuthentication: OAuth 2.1 (Authorization Code + PKCE)`,
  },
  {
    name: 'Claude',
    note: 'Claude clients that support remote Streamable HTTP MCP servers and OAuth.',
    config: (url: string) => `claude mcp add --transport http twiggy-genie ${url}`,
  },
  {
    name: 'Codex',
    note: 'Run the first command in your terminal. If it signs you in automatically, skip the second. If the browser does not open, open the URL printed by Codex.',
    config: (url: string) =>
      `codex mcp add twiggy-genie --url ${url}\ncodex mcp login twiggy-genie`,
  },
  {
    name: 'Cursor',
    note: 'Paste this into Cursor’s MCP server settings.',
    config: (url: string) => `{
  "mcpServers": {
    "twiggy-genie": {
      "url": "${url}"
    }
  }
}`,
  },
  {
    name: 'VS Code',
    note: 'Add this Streamable HTTP server to .vscode/mcp.json and use the client OAuth flow.',
    config: (url: string) => `{
  "servers": {
    "twiggy-genie": {
      "type": "http",
      "url": "${url}"
    }
  }
}`,
  },
  {
    name: 'Other MCP clients',
    note: 'Choose Streamable HTTP and OAuth 2.1 Authorization Code + PKCE. Bearer tokens remain a legacy fallback.',
    config: (url: string) => `Server URL: ${url}\nAuthorization: OAuth 2.1 + PKCE`,
  },
] as const

export default function IntegrationsPage() {
  const integrationResource = useResource('mcp-integration', () => fetchMcpIntegration())
  const appsResource = useResource('oauth-applications', (signal) =>
    fetchConnectedApplications(signal),
  )
  const integration: McpIntegration | null = integrationResource.data ?? null
  const [newToken, setNewToken] = useState<McpTokenCreated | null>(null)
  const [days, setDays] = useState(30)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const notify = useNotify()

  async function generate() {
    setBusy(true)
    setError(null)
    try {
      const token = await createMcpToken(days)
      setNewToken(token)
      integrationResource.reload()
    } catch (cause) {
      setError(cause)
    } finally {
      setBusy(false)
    }
  }

  async function revokeApp(clientId: string) {
    setBusy(true)
    setError(null)
    try {
      await revokeConnectedApplication(clientId)
      notify('Application access revoked')
      appsResource.reload()
    } catch (cause) {
      setError(cause)
    } finally {
      setBusy(false)
    }
  }

  async function revoke(token: McpTokenSummary) {
    if (token.status !== 'active') return
    setBusy(true)
    try {
      await revokeMcpToken(token.id)
      if (token.id === newToken?.id) setNewToken(null)
      notify('MCP token revoked')
      integrationResource.reload()
    } catch (cause) {
      setError(cause)
    } finally {
      setBusy(false)
    }
  }

  const generatedToken = newToken?.token
  const message =
    error || integrationResource.error ? errorMessage(error ?? integrationResource.error) : null
  return (
    <Box sx={{ maxWidth: 820, mx: 'auto' }}>
      <PageHeader title="AI Integrations">
        Connect a compatible AI assistant to Twiggy Genie’s real MCP server. Every external client
        uses your account’s diet, allergens, budget, cart and order safety rules.
      </PageHeader>
      {message ? (
        <Alert severity="error" sx={{ mb: 2 }}>
          {message}
        </Alert>
      ) : null}
      {!integration ? (
        <Button startIcon={<RefreshIcon />} onClick={integrationResource.reload}>
          Load integration settings
        </Button>
      ) : (
        <Stack spacing={3}>
          <Paper component="section" sx={{ p: { xs: 2, sm: 3 } }}>
            <Stack direction="row" spacing={1.5} sx={{ alignItems: 'center' }}>
              <HubIcon color="primary" />
              <Typography variant="h3" component="h2">
                Remote MCP server
              </Typography>
            </Stack>
            <Typography variant="body2" color="textSecondary" sx={{ mt: 1 }}>
              Streamable HTTP with OAuth 2.1 Authorization Code + PKCE. Compatible clients open
              Twiggy Genie in your browser so you can sign in and approve their requested
              permissions.
            </Typography>
            <Box
              component="code"
              sx={{ display: 'block', mt: 2, p: 1.5, bgcolor: 'sunken', overflowX: 'auto' }}
            >
              {integration.server_url}
            </Box>
          </Paper>

          <Paper component="section" sx={{ p: { xs: 2, sm: 3 } }}>
            <Typography variant="h3" component="h2">
              Generate an access token
            </Typography>
            <Typography variant="body2" color="textSecondary" sx={{ mt: 0.75 }}>
              The secret is shown once. Twiggy stores only its hash, so it cannot be displayed
              again.
            </Typography>
            <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.5} sx={{ mt: 2 }}>
              <Select
                size="small"
                value={days}
                onChange={(event) => setDays(Number(event.target.value))}
              >
                <MenuItem value={7}>Expires in 7 days</MenuItem>
                <MenuItem value={30}>Expires in 30 days</MenuItem>
                <MenuItem value={90}>Expires in 90 days</MenuItem>
              </Select>
              <Button variant="contained" loading={busy} onClick={() => void generate()}>
                Generate access token
              </Button>
            </Stack>
            {generatedToken ? <TokenReveal token={generatedToken} /> : null}
          </Paper>

          <TokenList
            tokens={integration.tokens}
            busy={busy}
            onRevoke={(token) => void revoke(token)}
          />
          {appsResource.error ? (
            <Alert severity="error" action={<Button onClick={appsResource.reload}>Retry</Button>}>
              Could not load connected applications. {errorMessage(appsResource.error)}
            </Alert>
          ) : (
            <ConnectedApplications
              apps={appsResource.data ?? []}
              loading={appsResource.loading}
              busy={busy}
              onRevoke={(clientId) => void revokeApp(clientId)}
            />
          )}
          <ClientInstructions url={integration.server_url} />
        </Stack>
      )}
    </Box>
  )
}

function ConnectedApplications({
  apps,
  loading,
  busy,
  onRevoke,
}: {
  apps: import('../api/integrations').ConnectedApplication[]
  loading: boolean
  busy: boolean
  onRevoke: (clientId: string) => void
}) {
  const format = useMemo(
    () =>
      new Intl.DateTimeFormat('en-IN', {
        dateStyle: 'medium',
        timeStyle: 'short',
        timeZone: 'Asia/Kolkata',
      }),
    [],
  )
  return (
    <Paper component="section" sx={{ p: { xs: 2, sm: 3 } }}>
      <Typography variant="h3" component="h2">
        Connected applications
      </Typography>
      <Typography variant="body2" color="textSecondary" sx={{ mt: 0.75 }}>
        Active means the app has an access or refresh token. Pending means it has yet to exchange
        the authorization code. Revoking access stops both tokens. To reconnect, start login from
        the assistant again. Times are in IST.
      </Typography>
      {loading ? <Typography sx={{ mt: 1 }}>Checking connected applications…</Typography> : null}
      {!loading && apps.length === 0 ? (
        <Typography sx={{ mt: 1 }}>No OAuth applications are connected.</Typography>
      ) : null}
      {apps.map((app) => (
        <Stack
          key={app.client_id}
          direction={{ xs: 'column', sm: 'row' }}
          spacing={1}
          sx={{ mt: 1.5, alignItems: { sm: 'center' } }}
        >
          <Box sx={{ flex: 1 }}>
            <Typography sx={{ fontWeight: 700, overflowWrap: 'anywhere' }}>
              <bdi>{app.client_name}</bdi>
            </Typography>
            <Typography variant="body2" color="textSecondary">
              {app.scopes.join(', ')} · Connected {format.format(new Date(app.connected_at))}
              {app.last_activity_at
                ? ` · Last used ${format.format(new Date(app.last_activity_at))}`
                : ''}
            </Typography>
          </Box>
          <Chip
            label={app.status}
            color={app.status === 'active' ? 'success' : 'default'}
            size="small"
          />
          {!app.revoked ? (
            <Button size="small" disabled={busy} onClick={() => onRevoke(app.client_id)}>
              Revoke
            </Button>
          ) : null}
        </Stack>
      ))}
    </Paper>
  )
}

function TokenReveal({ token }: { token: string }) {
  const notify = useNotify()
  const [copied, setCopied] = useState(false)
  async function copy() {
    try {
      await navigator.clipboard.writeText(token)
    } catch {
      // Some browsers require a permission prompt for the modern API. Keep
      // Copy useful without sending the secret anywhere or failing the page.
      const textarea = document.createElement('textarea')
      textarea.value = token
      textarea.setAttribute('readonly', '')
      textarea.style.position = 'fixed'
      textarea.style.opacity = '0'
      document.body.appendChild(textarea)
      textarea.select()
      document.execCommand('copy')
      textarea.remove()
    }
    setCopied(true)
    notify('Access token copied')
  }
  return (
    <Alert severity="warning" sx={{ mt: 2 }}>
      <Typography variant="body2" sx={{ mb: 1 }}>
        Copy this token now. It will not be shown again.
      </Typography>
      <Stack
        direction={{ xs: 'column', sm: 'row' }}
        spacing={1}
        sx={{ alignItems: { sm: 'center' } }}
      >
        <Box component="code" sx={{ wordBreak: 'break-all' }}>
          {token}
        </Box>
        <Button size="small" startIcon={<ContentCopyIcon />} onClick={() => void copy()}>
          {copied ? 'Copied' : 'Copy'}
        </Button>
      </Stack>
    </Alert>
  )
}

function TokenList({
  tokens,
  busy,
  onRevoke,
}: {
  tokens: McpTokenSummary[]
  busy: boolean
  onRevoke: (token: McpTokenSummary) => void
}) {
  const format = useMemo(
    () =>
      new Intl.DateTimeFormat('en-IN', {
        dateStyle: 'medium',
        timeStyle: 'short',
        timeZone: 'Asia/Kolkata',
      }),
    [],
  )
  return (
    <Paper component="section" sx={{ p: { xs: 2, sm: 3 } }}>
      <Typography variant="h3" component="h2">
        Your MCP tokens
      </Typography>
      {tokens.length === 0 ? (
        <Typography color="textSecondary" sx={{ mt: 1 }}>
          No tokens yet.
        </Typography>
      ) : (
        <Stack divider={<Divider flexItem />} sx={{ mt: 1 }}>
          {tokens.map((token) => (
            <Stack
              key={token.id}
              direction={{ xs: 'column', sm: 'row' }}
              spacing={1}
              sx={{ py: 1.5 }}
            >
              <Box sx={{ flex: 1 }}>
                <Typography component="code">{token.token_hint}••••</Typography>
                <Typography variant="body2" color="textSecondary">
                  Created {format.format(new Date(token.created_at))} · Expires{' '}
                  {format.format(new Date(token.expires_at))}
                </Typography>
              </Box>
              <Chip
                size="small"
                label={token.status}
                color={token.status === 'active' ? 'success' : 'default'}
              />
              <Button
                size="small"
                disabled={busy || token.status !== 'active'}
                onClick={() => onRevoke(token)}
              >
                Revoke
              </Button>
            </Stack>
          ))}
        </Stack>
      )}
    </Paper>
  )
}

function ClientInstructions({ url }: { url: string }) {
  return (
    <Paper component="section" sx={{ p: { xs: 2, sm: 3 } }}>
      <Typography variant="h3" component="h2">
        Connect an AI assistant
      </Typography>
      <Typography variant="body2" color="textSecondary" sx={{ mt: 0.75, mb: 2 }}>
        Use the MCP URL below in a client that supports OAuth 2.1 with PKCE. The client should
        discover Twiggy’s authorization server, open the consent screen, and store its own tokens.
        No manual token copying is required for OAuth-capable clients. Legacy Bearer tokens remain
        available above for clients that do not support OAuth.
      </Typography>
      <Stack spacing={2}>
        {CLIENTS.map((client) => (
          <Box key={client.name}>
            <Typography sx={{ fontWeight: 700 }}>{client.name}</Typography>
            <Typography variant="body2" color="textSecondary">
              {client.note}
            </Typography>
            <Box
              component="pre"
              sx={{
                p: 1.5,
                mt: 1,
                mb: 0,
                overflowX: 'auto',
                bgcolor: 'sunken',
                fontSize: '0.82rem',
              }}
            >
              {client.config(url)}
            </Box>
          </Box>
        ))}
      </Stack>
    </Paper>
  )
}
