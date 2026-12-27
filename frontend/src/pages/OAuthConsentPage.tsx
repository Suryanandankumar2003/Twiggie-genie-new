import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Paper from '@mui/material/Paper'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { useState } from 'react'
import { Navigate, useLocation, useSearchParams } from 'react-router'

import { approveOAuthConsent, denyOAuthConsent, fetchOAuthConsent } from '../api/integrations'
import PageHeader from '../components/PageHeader'
import { useAuth } from '../context/auth'
import { useResource } from '../hooks/useResource'
import { errorMessage } from '../utils/errors'

const LABELS: Record<string, string> = {
  'commerce:read': 'Browse restaurants, menus, cart and order status',
  'commerce:write': 'Change your cart, preview orders, place confirmed orders and cancel orders',
}

export default function OAuthConsentPage() {
  const { user } = useAuth()
  const location = useLocation()
  const [params] = useSearchParams()
  const requestId = params.get('request_id')
  const consentId = requestId ?? ''
  const resource = useResource(
    user && requestId ? `oauth-consent:${user.email}:${requestId}` : null,
    (signal) => fetchOAuthConsent(consentId, signal),
  )
  const [busy, setBusy] = useState(false)
  const [actionError, setActionError] = useState<unknown>(null)

  if (!user) return <Navigate to="/login" replace state={{ from: location }} />
  if (!requestId) return <Alert severity="error">This authorization link is incomplete.</Alert>

  const consent = resource.data
  async function finish(allow: boolean) {
    setBusy(true)
    setActionError(null)
    try {
      const result = allow
        ? await approveOAuthConsent(consentId)
        : await denyOAuthConsent(consentId)
      window.location.assign(result.redirect_url)
    } catch (error) {
      setActionError(error)
      setBusy(false)
    }
  }

  return (
    <Box sx={{ maxWidth: 680, mx: 'auto' }}>
      <PageHeader title="Authorize AI assistant">
        Review what this application can access before it connects to your Twiggy Genie account.
      </PageHeader>
      {resource.error || actionError ? (
        <Alert severity="error">{errorMessage(actionError ?? resource.error)}</Alert>
      ) : null}
      {consent ? (
        <Paper component="section" sx={{ p: { xs: 2, sm: 4 } }}>
          <Typography variant="h2" component="h2" sx={{ overflowWrap: 'anywhere' }}>
            <bdi>{consent.client_name}</bdi>
          </Typography>
          <Typography sx={{ mt: 1 }}>
            Signed in as{' '}
            <strong>{consent.account_email ?? user.name ?? 'your Twiggy Genie account'}</strong>
          </Typography>
          <Typography variant="body2" color="textSecondary" sx={{ mt: 2 }}>
            This assistant will call Twiggy Genie’s remote MCP server. It will not receive your
            password or Groq credentials.
          </Typography>
          <Alert severity="warning" sx={{ mt: 2, overflowWrap: 'anywhere' }}>
            The app supplied its own name. Approve only if you started this connection and trust the
            callback destination{' '}
            <strong>
              <bdi>{consent.redirect_origin}</bdi>
            </strong>
            .
          </Alert>
          <Typography variant="h3" component="h3" sx={{ mt: 3 }}>
            Requested permissions
          </Typography>
          <Stack spacing={1} sx={{ mt: 1 }}>
            {consent.scopes.map((scope) => (
              <Box key={scope} sx={{ p: 1.5, bgcolor: 'sunken', borderRadius: 1 }}>
                <Typography sx={{ fontWeight: 700 }}>{scope}</Typography>
                <Typography variant="body2">{LABELS[scope] ?? 'Twiggy Genie data'}</Typography>
              </Box>
            ))}
          </Stack>
          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.5} sx={{ mt: 3 }}>
            <Button variant="contained" loading={busy} onClick={() => void finish(true)}>
              Allow access
            </Button>
            <Button color="inherit" disabled={busy} onClick={() => void finish(false)}>
              Deny
            </Button>
          </Stack>
        </Paper>
      ) : resource.loading ? (
        <Typography>Loading authorization request…</Typography>
      ) : null}
    </Box>
  )
}
