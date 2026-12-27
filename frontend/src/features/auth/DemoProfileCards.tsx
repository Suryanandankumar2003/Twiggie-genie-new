import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Card from '@mui/material/Card'
import CardContent from '@mui/material/CardContent'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'

import type { DemoProfileId } from '../../api/auth'
import { DEMO_PROFILES } from './demoProfiles'

interface DemoProfileCardsProps {
  busy: boolean
  onSelect: (profileId: DemoProfileId) => void
  horizontal?: boolean
}

export default function DemoProfileCards({ busy, onSelect, horizontal = false }: DemoProfileCardsProps) {
  return (
    <Stack
      spacing={1.5}
      sx={
        horizontal
          ? { display: 'grid', gridTemplateColumns: { xs: '1fr', md: 'repeat(3, minmax(0, 1fr))' } }
          : undefined
      }
    >
      {DEMO_PROFILES.map((profile) => (
        <Card key={profile.id} variant="outlined">
          <CardContent sx={{ '&:last-child': { pb: 2 } }}>
            <Stack spacing={1.5}>
              <Stack direction="row" spacing={1.5} sx={{ alignItems: 'center' }}>
                <Box
                  aria-hidden="true"
                  sx={{
                    width: 42,
                    height: 42,
                    borderRadius: '50%',
                    display: 'grid',
                    placeItems: 'center',
                    bgcolor: 'secondary.main',
                    color: 'secondary.contrastText',
                    fontWeight: 700,
                    flexShrink: 0,
                  }}
                >
                  {profile.initials}
                </Box>
                <Box sx={{ flexGrow: 1, minWidth: 0 }}>
                  <Typography sx={{ fontWeight: 700 }}>{profile.name}</Typography>
                  <Typography variant="body2" color="textSecondary">
                    {profile.city} · {profile.diet}
                  </Typography>
                  <Typography variant="caption" color="textSecondary">
                    Allergens: {profile.allergens} · Budget: ₹{profile.budget}
                  </Typography>
                </Box>
              </Stack>
              <Button
                fullWidth
                size="small"
                variant="outlined"
                loading={busy}
                onClick={() => onSelect(profile.id)}
              >
                Continue as {profile.name}
              </Button>
            </Stack>
          </CardContent>
        </Card>
      ))}
    </Stack>
  )
}
