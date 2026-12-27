import AutoAwesomeOutlinedIcon from '@mui/icons-material/AutoAwesomeOutlined'
import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Card from '@mui/material/Card'
import CardContent from '@mui/material/CardContent'
import Divider from '@mui/material/Divider'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { Link as RouterLink } from 'react-router'

import type { DemoProfileId } from '../../api/auth'
import DemoProfileCards from '../auth/DemoProfileCards'

interface PublicAccountChoicesProps {
  busy: boolean
  error: string | null
  onDemoSelect: (profileId: DemoProfileId) => void
}

export default function PublicAccountChoices({
  busy,
  error,
  onDemoSelect,
}: PublicAccountChoicesProps) {
  return (
    <Box component="section" aria-label="Choose an account experience">
      <Stack spacing={3}>
        <Card
          sx={{
            border: 2,
            borderColor: 'primary.main',
            backgroundImage:
              'linear-gradient(135deg, rgba(var(--mui-palette-primary-mainChannel) / 0.11), transparent 65%)',
          }}
        >
          <CardContent sx={{ p: { xs: 2.5, sm: 3.5 } }}>
            <Stack spacing={2}>
              <Stack direction="row" spacing={1.25} sx={{ alignItems: 'center' }}>
                <AutoAwesomeOutlinedIcon color="primary" />
                <Typography variant="h2" component="h2">
                  Make it yours
                </Typography>
              </Stack>
              <Typography color="textSecondary" sx={{ maxWidth: '70ch' }}>
                Create your personal account to enjoy the complete Twiggy Genie experience with
                your own preferences, delivery address and saved order history.
              </Typography>
              <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.5}>
                <Button component={RouterLink} to="/register" variant="contained" size="large">
                  Create Account
                </Button>
                <Button component={RouterLink} to="/login" variant="outlined" size="large">
                  Log In
                </Button>
              </Stack>
            </Stack>
          </CardContent>
        </Card>

        <Divider />

        <Box>
          <Typography variant="h2" component="h2">
            Just exploring? Try a demo
          </Typography>
          <Typography color="textSecondary" sx={{ mt: 1, mb: 2 }}>
            Experience Twiggy Genie instantly without registration.
          </Typography>
          <Alert severity="info" sx={{ mb: 2 }}>
            Demo accounts are temporary and start fresh on every login. Register to save your
            preferences, conversations and order history.
          </Alert>
          {error ? <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert> : null}
          <DemoProfileCards busy={busy} horizontal onSelect={onDemoSelect} />
        </Box>
      </Stack>
    </Box>
  )
}
