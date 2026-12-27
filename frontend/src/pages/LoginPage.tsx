import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Divider from '@mui/material/Divider'
import Link from '@mui/material/Link'
import Stack from '@mui/material/Stack'
import TextField from '@mui/material/TextField'
import Typography from '@mui/material/Typography'
import { type FormEvent, useState } from 'react'
import { Link as RouterLink, Navigate, useLocation } from 'react-router'

import FormError from '../components/FormError'
import { useAuth } from '../context/auth'
import AuthPage from '../features/auth/AuthPage'
import PasswordField from '../features/auth/PasswordField'
import { useReturnPath } from '../features/auth/useReturnPath'
import { useSubmit } from '../hooks/useSubmit'
import { fieldErrors } from '../utils/errors'
import type { DemoProfileId } from '../api/auth'
import DemoProfileCards from '../features/auth/DemoProfileCards'

export default function LoginPage() {
  const { user, ended, login, demoLogin } = useAuth()
  const returnPath = useReturnPath()
  const { state } = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const { busy, error, submit } = useSubmit(() => login({ email: email.trim(), password }))
  const demo = useSubmit((profileId: DemoProfileId) => demoLogin(profileId))
  const errors = fieldErrors(error)

  if (user) return <Navigate to={returnPath} replace />

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    void submit()
  }

  return (
    <AuthPage
      title="Log in"
      intro={
        <>
          New here?{' '}
          <Link component={RouterLink} to="/register" state={state}>
            Create an account
          </Link>
        </>
      }
    >
      <Stack component="form" spacing={2.5} onSubmit={onSubmit}>
        {ended === 'expired' && !error ? (
          <Alert severity="info">Your session has ended. Log in again to carry on.</Alert>
        ) : null}
        <TextField
          required
          autoFocus
          type="email"
          name="email"
          label="Email"
          autoComplete="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          error={'email' in errors}
          helperText={errors.email}
        />
        <PasswordField
          required
          name="password"
          label="Password"
          autoComplete="current-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          error={'password' in errors}
          helperText={errors.password}
        />
        <FormError error={error} fields={['email', 'password']} />
        <Button type="submit" size="large" variant="contained" loading={busy}>
          Log in
        </Button>
      </Stack>

      <Divider sx={{ my: 3 }}>or</Divider>
      <Stack spacing={1.5}>
        <Box>
          <Typography variant="h6">Try a Demo Account</Typography>
          <Typography variant="body2" color="textSecondary">
            Start with a fresh isolated account. No password or personal details are required.
          </Typography>
        </Box>
        <FormError error={demo.error} fields={[]} />
        <DemoProfileCards busy={demo.busy || busy} onSelect={(profileId) => void demo.submit(profileId)} />
      </Stack>
    </AuthPage>
  )
}
