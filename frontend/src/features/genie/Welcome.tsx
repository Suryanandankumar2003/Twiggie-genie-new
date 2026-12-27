import Box from '@mui/material/Box'
import ButtonBase from '@mui/material/ButtonBase'
import Skeleton from '@mui/material/Skeleton'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'

import { searchDishes } from '../../api/catalog'
import ErrorState from '../../components/ErrorState'
import { useProfile } from '../../context/profile'
import { useAuth } from '../../context/auth'
import { useResource } from '../../hooks/useResource'
import { profileRules } from '../../utils/profile'
import { suggestionsFor } from './suggestions'

/** An empty chat: what the genie knows about the user, and ways to begin. */
export default function Welcome({
  busy,
  onPick,
}: {
  busy: boolean
  onPick: (message: string) => void
}) {
  const { user } = useAuth()
  const { profile, error, reload } = useProfile()
  const dishes = useResource(profile ? `suggestions:${profile.updated_at}` : null, (signal) =>
    searchDishes({ limit: 20 }, signal),
  )

  let ideas = [0, 1, 2, 3].map((row) => <Skeleton key={row} variant="rounded" height={50} />)
  if (profile && !dishes.loading) {
    const suggestions = user?.is_demo
      ? [
          'Find vegetarian food under ₹300',
          'Find Jain-friendly food',
          'Show something spicy',
          'Show my cart',
        ]
      : suggestionsFor(profile, dishes.data?.items ?? [])
    ideas = suggestions.map((idea) => (
      <ButtonBase
        key={idea}
        disabled={busy}
        onClick={() => onPick(idea)}
        sx={{
          justifyContent: 'flex-start',
          textAlign: 'left',
          px: 2,
          py: 1.5,
          borderRadius: 3,
          border: 1,
          borderColor: 'genie.border',
          bgcolor: 'genie.background',
          typography: 'body1',
          '&:hover, &.Mui-focusVisible': { borderColor: 'secondary.dark' },
        }}
      >
        {idea}
      </ButtonBase>
    ))
  }

  return (
    <Box sx={{ maxWidth: 640 }}>
      <Typography variant="h2" component="h1">
        What do you feel like eating?
      </Typography>
      <Typography color="textSecondary" sx={{ mt: 1, mb: 3 }}>
        Write in English, Hindi or Hinglish. You always see the full order before anything is
        placed.
        {profile ? ` Your rules: ${profileRules(profile).join(', ')}.` : ''}
      </Typography>
      {!profile && error ? (
        <ErrorState error={error} onRetry={reload} />
      ) : (
        <Stack spacing={1}>{ideas}</Stack>
      )}
    </Box>
  )
}
