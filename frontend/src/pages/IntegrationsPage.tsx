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
  fetchMcpIntegration,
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
    name: 'Claude',
    note: 'Claude Code and Claude clients that support remote HTTP MCP servers.',
    config: (url: string) => `claude mcp add --transport http twiggy-genie ${url}`,
  },
  {
    name: 'Codex',
    note: 'Add a remote HTTP MCP server in your Codex MCP configuration.',
    config: (url: string) => `{
  "mcp_servers": {
    "twiggy-genie": {
      "url": "${url}",
      "headers": { "Authorization": "Bearer YOUR_TOKEN" }
    }
  }
}`,
  },
  {
    name: 'Cursor',
    note: 'Paste this into Cursor’s MCP server settings.',
    config: (url: string) => `{
  "mcpServers": {
    "twiggy-genie": {
      "url": "${url}",
      "headers": { "Authorization": "Bearer YOUR_TOKEN" }
    }
  }
}`,
  },
  {
    name: 'VS Code',
    note: 'Add this HTTP server to .vscode/mcp.json.',
    config: (url: string) => `{
  "servers": {
    "twiggy-genie": {
      "type": "http",
      "url": "${url}",
      "headers": { "Authorization": "Bearer YOUR_TOKEN" }
    }
  }
}`,
  },
  {
    name: 'Other MCP clients',
    note: 'Choose Streamable HTTP and send this header on every request.',
    config: (url: string) => `Server URL: ${url}
Authorization: Bearer YOUR_TOKEN`,
  },
] as const

export default function IntegrationsPage() {
  const integrationResource = useResource('mcp-integration', () => fetchMcpIntegration())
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

  async function revoke(token: McpTokenSummary) {
    if (token.status !== 'active') return
    setBusy(true)
    try {
      await revokeMcpToken(token.id)
      notify('MCP token revoked')
      integrationResource.reload()
    } catch (cause) {
      setError(cause)
    } finally {
      setBusy(false)
    }
  }

  const generatedToken = newToken?.token
  const message = error || integrationResource.error ? errorMessage(error ?? integrationResource.error) : null
  return (
    <Box sx={{ maxWidth: 820, mx: 'auto' }}>
      <PageHeader title="AI Integrations">
        Connect a compatible AI assistant to Twiggy Genie’s real MCP server. Every external client
        uses your account’s diet, allergens, budget, cart and order safety rules.
      </PageHeader>
      {message ? <Alert severity="error" sx={{ mb: 2 }}>{message}</Alert> : null}
      {!integration ? (
        <Button startIcon={<RefreshIcon />} onClick={integrationResource.reload}>
          Load integration settings
        </Button>
      ) : (
        <Stack spacing={3}>
          <Paper component="section" sx={{ p: { xs: 2, sm: 3 } }}>
            <Stack direction="row" spacing={1.5} sx={{ alignItems: 'center' }}>
              <HubIcon color="primary" />
              <Typography variant="h3" component="h2">Remote MCP server</Typography>
            </Stack>
            <Typography variant="body2" color="textSecondary" sx={{ mt: 1 }}>
              Streamable HTTP with a Bearer token. One-click OAuth connections are not implemented;
              setup below is manual and explicit.
            </Typography>
            <Box component="code" sx={{ display: 'block', mt: 2, p: 1.5, bgcolor: 'sunken', overflowX: 'auto' }}>
              {integration.server_url}
            </Box>
          </Paper>

          <Paper component="section" sx={{ p: { xs: 2, sm: 3 } }}>
            <Typography variant="h3" component="h2">Generate an access token</Typography>
            <Typography variant="body2" color="textSecondary" sx={{ mt: 0.75 }}>
              The secret is shown once. Twiggy stores only its hash, so it cannot be displayed again.
            </Typography>
            <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.5} sx={{ mt: 2 }}>
              <Select size="small" value={days} onChange={(event) => setDays(Number(event.target.value))}>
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

          <TokenList tokens={integration.tokens} busy={busy} onRevoke={(token) => void revoke(token)} />
          <ClientInstructions url={integration.server_url} />
        </Stack>
      )}
    </Box>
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
      <Typography variant="body2" sx={{ mb: 1 }}>Copy this token now. It will not be shown again.</Typography>
      <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1} sx={{ alignItems: { sm: 'center' } }}>
        <Box component="code" sx={{ wordBreak: 'break-all' }}>{token}</Box>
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
  const format = useMemo(() => new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }), [])
  return (
    <Paper component="section" sx={{ p: { xs: 2, sm: 3 } }}>
      <Typography variant="h3" component="h2">Your MCP tokens</Typography>
      {tokens.length === 0 ? <Typography color="textSecondary" sx={{ mt: 1 }}>No tokens yet.</Typography> : (
        <Stack divider={<Divider flexItem />} sx={{ mt: 1 }}>
          {tokens.map((token) => (
            <Stack key={token.id} direction={{ xs: 'column', sm: 'row' }} spacing={1} sx={{ py: 1.5 }}>
              <Box sx={{ flex: 1 }}>
                <Typography component="code">{token.token_hint}••••</Typography>
                <Typography variant="body2" color="textSecondary">
                  Created {format.format(new Date(token.created_at))} · Expires {format.format(new Date(token.expires_at))}
                </Typography>
              </Box>
              <Chip size="small" label={token.status} color={token.status === 'active' ? 'success' : 'default'} />
              <Button size="small" disabled={busy || token.status !== 'active'} onClick={() => onRevoke(token)}>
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
      <Typography variant="h3" component="h2">Manual client setup</Typography>
      <Typography variant="body2" color="textSecondary" sx={{ mt: 0.75, mb: 2 }}>
        These examples use the supported HTTP Bearer authentication method. Replace YOUR_TOKEN
        locally; never commit a real token or paste it into a public prompt.
      </Typography>
      <Stack spacing={2}>
        {CLIENTS.map((client) => (
          <Box key={client.name}>
            <Typography sx={{ fontWeight: 700 }}>{client.name}</Typography>
            <Typography variant="body2" color="textSecondary">{client.note}</Typography>
            <Box component="pre" sx={{ p: 1.5, mt: 1, mb: 0, overflowX: 'auto', bgcolor: 'sunken', fontSize: '0.82rem' }}>
              {client.config(url)}
            </Box>
          </Box>
        ))}
      </Stack>
    </Paper>
  )
}
