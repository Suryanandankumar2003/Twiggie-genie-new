import MapOutlinedIcon from '@mui/icons-material/MapOutlined'
import MyLocationIcon from '@mui/icons-material/MyLocation'
import SearchIcon from '@mui/icons-material/Search'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import CircularProgress from '@mui/material/CircularProgress'
import Divider from '@mui/material/Divider'
import Link from '@mui/material/Link'
import Paper from '@mui/material/Paper'
import Skeleton from '@mui/material/Skeleton'
import Stack from '@mui/material/Stack'
import TextField from '@mui/material/TextField'
import Typography from '@mui/material/Typography'
import { type FormEvent, useEffect, useState } from 'react'
import { Link as RouterLink, useNavigate } from 'react-router'

import { fetchCities } from '../api/catalog'
import { searchAddress, type AddressSearchResult } from '../api/profile'
import ErrorState from '../components/ErrorState'
import FormError from '../components/FormError'
import PageHeader from '../components/PageHeader'
import { useCart } from '../context/cart'
import { useNotify } from '../context/notifications'
import { useProfile } from '../context/profile'
import { isLocationLabel } from '../features/profile/address'
import CitySelect from '../features/profile/CitySelect'
import MapLocationPicker, { type MapCoordinate } from '../features/profile/MapLocationPicker'
import { useDeliveryPin } from '../features/profile/useDeliveryPin'
import { useSubmit } from '../hooks/useSubmit'
import type { Address, AddressInput, Profile } from '../types/account'
import { fieldErrors } from '../utils/errors'

// The label the backend gives to "somewhere in this city", when the user never
// entered a street. Such an address must not be offered for editing.
const NO_STREET_LABEL = 'City reference point'
const INDIA_CENTER = { lat: 22.9734, lng: 78.6569 }

export default function AddressPage() {
  const { profile, error, reload } = useProfile()
  return (
    <Box sx={{ maxWidth: 640, mx: 'auto' }}>
      <PageHeader title="Delivery address">
        Restaurants deliver within their own city, and delivery times are measured from here.
      </PageHeader>
      {profile ? <AddressForm profile={profile} /> : null}
      {!profile && error ? <ErrorState error={error} onRetry={reload} /> : null}
      {!profile && !error ? <Skeleton variant="rounded" height={420} /> : null}
    </Box>
  )
}

function AddressForm({ profile }: { profile: Profile }) {
  const { save } = useProfile()
  const { refresh } = useCart()
  const notify = useNotify()
  const navigate = useNavigate()
  const street = streetAddress(profile)
  const legacyPin = street && isLocationLabel(street.line1)
  const [city, setCity] = useState(profile.city ?? '')
  const [defaults, setDefaults] = useState({
    label: legacyPin ? 'Home' : (street?.label ?? 'Home'),
    line1: legacyPin ? '' : (street?.line1 ?? ''),
    line2: street?.line2 ?? '',
    pincode: street?.pincode ?? '',
  })
  // A field the customer has typed takes precedence over a map suggestion.
  const [edits, setEdits] = useState<Partial<typeof defaults>>({})
  const lines = { ...defaults, ...edits }
  const [position, setPosition] = useState(
    street?.location_source === 'user_provided' ? { lat: street.lat, lng: street.lng } : null,
  )
  const [mapCenter, setMapCenter] = useState<MapCoordinate | null>(null)
  const [search, setSearch] = useState('')
  const [searchResults, setSearchResults] = useState<AddressSearchResult[]>([])
  const [searching, setSearching] = useState(false)
  const [searchError, setSearchError] = useState('')
  const openMap = useSubmit(async () => {
    if (position) {
      setMapCenter(position)
      return
    }
    const { items } = await fetchCities()
    const selectedCity = items.find((item) => item.name === city)
    setMapCenter(selectedCity?.reference_point ?? INDIA_CENTER)
  })
  const location = useDeliveryPin((pin, suggestion) => {
    setCity(suggestion.city)
    setPosition(pin)
    setMapCenter((current) => current && pin)
    setDefaults((previous) => ({
      label: previous.label,
      line1: suggestion.line1 ?? '',
      line2: suggestion.line2 ?? '',
      pincode: suggestion.pincode ?? '',
    }))
  })

  useEffect(() => {
    if (!mapCenter || search.trim().length < 2) {
      return
    }
    const controller = new AbortController()
    const timer = setTimeout(() => {
      setSearching(true)
      void searchAddress(search.trim(), city || undefined, controller.signal)
        .then(setSearchResults)
        .catch((cause: unknown) => {
          if (!controller.signal.aborted) {
            setSearchResults([])
            setSearchError(cause instanceof Error ? cause.message : 'Search is unavailable right now.')
          }
        })
        .finally(() => {
          if (!controller.signal.aborted) setSearching(false)
        })
    }, 350)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [city, mapCenter, search])

  function changeCity(value: string) {
    location.clear()
    setPosition(null)
    setMapCenter(null)
    setCity(value)
    setDefaults((previous) => ({ ...previous, line1: '', line2: '', pincode: '' }))
  }

  // The city and the address always travel together, so they can never disagree.
  const { busy, error, submit } = useSubmit(async (address: AddressInput | null) => {
    await save({ city, address })
    notify('Delivery address saved')
    void refresh() // another city or distance changes the cart
    await navigate('/profile')
  })
  const errors = fieldErrors(error)
  const lookingUp = location.pending !== null
  const invalidStreet = isLocationLabel(lines.line1)
  const serviceability = location.problem
    ? 'Outside service area'
    : lookingUp
      ? 'Checking delivery availability…'
      : position
        ? `Delivery available in ${city}`
        : 'Choose a pin to check delivery availability'
  const visibleSearchResults = mapCenter && search.trim().length >= 2 ? searchResults : []

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    if (lookingUp || invalidStreet || !lines.line1.trim()) return
    void submit({
      label: lines.label.trim() || undefined,
      line1: lines.line1.trim(),
      line2: lines.line2.trim() || null,
      pincode: lines.pincode.trim() || null,
      ...position,
    })
  }

  function line(name: keyof typeof lines) {
    const problem =
      name === 'line1' && invalidStreet
        ? 'Enter a house, building or street for delivery.'
        : errors[`address.${name}`]
    return {
      name,
      value: lines[name],
      onChange: (event: { target: { value: string } }) =>
        setEdits({ ...edits, [name]: event.target.value }),
      error: problem !== undefined,
      helperText: problem,
    }
  }

  return (
    <Stack
      component="form"
      spacing={2.5}
      onSubmit={onSubmit}
      sx={{
        display: 'grid',
        gridTemplateColumns: { xs: 'minmax(0, 1fr)', md: 'minmax(0, 1.35fr) minmax(300px, .75fr)' },
        columnGap: { md: 3 },
        alignItems: 'start',
      }}
    >
      <Box sx={{ gridColumn: { xs: '1', md: '1 / -1' }, width: '100%' }}>
        <CitySelect required value={city} onChange={changeCity} error={errors.city} />
      </Box>
      <Box sx={{ p: 2, borderRadius: 3, bgcolor: 'sunken', gridColumn: { xs: '1', md: '1' }, width: '100%' }}>
        <Typography role="status">
          {location.pending === 'gps'
            ? 'Finding your device…'
            : lookingUp
              ? 'Finding the address for this pin…'
              : position
                ? `Pin selected in ${city}. ${
                    defaults.line1
                      ? 'Check the address below and add your house or flat number.'
                      : 'Enter your house or building and street below.'
                  }`
                : 'Choose a pin to fill the address, or enter it below.'}
        </Typography>
        <Typography variant="body2" color="textSecondary" sx={{ mt: 0.5 }}>
          Address lookup shares rounded coordinates with Photon. Map data ©{' '}
          <Link href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">
            OpenStreetMap contributors
          </Link>
          .
        </Typography>
        {location.problem ? (
          <Typography role="alert" color="error" variant="body2" sx={{ mt: 0.5 }}>
            {location.problem}
          </Typography>
        ) : null}
        <Stack direction="row" useFlexGap spacing={1} sx={{ mt: 1.5, flexWrap: 'wrap' }}>
          <Button
            variant="outlined"
            startIcon={<MyLocationIcon />}
            disabled={busy}
            loading={location.pending === 'gps'}
            loadingPosition="start"
            onClick={() => void location.pick()}
          >
            Use my location
          </Button>
          <Button
            variant="outlined"
            startIcon={<MapOutlinedIcon />}
            loading={openMap.busy}
            loadingPosition="start"
            disabled={busy}
            aria-expanded={!!mapCenter}
            onClick={() => (mapCenter ? setMapCenter(null) : void openMap.submit())}
          >
            {mapCenter ? 'Hide map' : 'Pick on map'}
          </Button>
          {position && !defaults.line1 ? (
            <Button disabled={busy || lookingUp} onClick={() => void location.pick(position)}>
              Find address for this pin
            </Button>
          ) : null}
          {position ? (
            <Button
              disabled={busy}
              onClick={() => {
                location.clear()
                setPosition(null)
              }}
            >
              Use the city centre
            </Button>
          ) : null}
        </Stack>
        {openMap.error ? (
          <Typography color="error" variant="body2" sx={{ mt: 1 }}>
            The map could not be opened. Check your connection and try again.
          </Typography>
        ) : null}
        {mapCenter ? (
          <Box sx={{ mt: 2 }}>
            <TextField
              fullWidth
              size="small"
              label="Search an address or landmark"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              slotProps={{
                input: {
                  startAdornment: <SearchIcon fontSize="small" sx={{ mr: 1, color: 'text.secondary' }} />,
                  endAdornment: searching ? <CircularProgress size={18} /> : null,
                },
              }}
              helperText="Search is limited to Twiggy Genie’s existing delivery cities."
            />
            {visibleSearchResults.length ? (
              <Paper variant="outlined" sx={{ mt: 0.75, overflow: 'hidden' }}>
                {visibleSearchResults.map((result, index) => (
                  <Button
                    key={`${result.lat}-${result.lng}`}
                    fullWidth
                    sx={{ justifyContent: 'flex-start', textAlign: 'left', px: 1.5, py: 1 }}
                    onClick={() => {
                      setSearchResults([])
                      setSearch(result.line1 ?? '')
                      setMapCenter({ lat: result.lat, lng: result.lng })
                      void location.pick({ lat: result.lat, lng: result.lng })
                    }}
                  >
                    <Box>
                      <Typography variant="body2">{result.line1 || `Result ${index + 1}`}</Typography>
                      <Typography variant="caption" color="text.secondary">
                        {[result.line2, result.city, result.pincode].filter(Boolean).join(', ')}
                      </Typography>
                    </Box>
                  </Button>
                ))}
              </Paper>
            ) : null}
            {searchError ? <Typography color="error" variant="caption">{searchError}</Typography> : null}
            <Typography variant="subtitle2" sx={{ mt: 1.5, mb: 0.75 }}>
              Move the map until the fixed pin is at your delivery point
            </Typography>
            <MapLocationPicker
              center={mapCenter}
              position={location.preview ?? position}
              onPick={(coordinate) => {
                if (!busy) void location.pick(coordinate)
              }}
              onMoveEnd={(coordinate) => {
                if (!busy) void location.pick(coordinate, true)
              }}
            />
            <Typography role="status" sx={{ mt: 1 }} color={location.problem ? 'error' : 'success.main'}>
              {serviceability}
            </Typography>
          </Box>
        ) : null}
      </Box>

      <Divider sx={{ gridColumn: { xs: '1', md: '2' }, width: '100%' }} />
      <Typography variant="subtitle1" sx={{ fontWeight: 700, gridColumn: { xs: '1', md: '2' } }}>
        Address details
      </Typography>

      <TextField sx={{ gridColumn: { xs: '1', md: '2' }, width: '100%' }} required label="House, street" autoComplete="address-line1" {...line('line1')} />
      <TextField sx={{ gridColumn: { xs: '1', md: '2' }, width: '100%' }} label="Area, landmark" autoComplete="address-line2" {...line('line2')} />
      <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2.5} sx={{ gridColumn: { xs: '1', md: '2' }, width: '100%' }}>
        <TextField label="PIN code" autoComplete="postal-code" {...line('pincode')} />
        <TextField label="Name of this address" {...line('label')} />
      </Stack>

      <Box sx={{ gridColumn: { xs: '1', md: '1 / -1' } }}>
        <FormError
          error={error}
          fields={['city', ...Object.keys(lines).map((name) => `address.${name}`)]}
        />
      </Box>
      <Stack direction="row" spacing={1.5} sx={{ alignItems: 'center', gridColumn: { xs: '1', md: '1 / -1' } }}>
        <Button
          type="submit"
          size="large"
          variant="contained"
          loading={busy}
          disabled={lookingUp || invalidStreet || !lines.line1.trim()}
        >
          Save address
        </Button>
        <Button size="large" component={RouterLink} to="/profile">
          Cancel
        </Button>
      </Stack>
      <Typography variant="body2" color="textSecondary" sx={{ gridColumn: { xs: '1', md: '1 / -1' } }}>
        Rather not give a street?{' '}
        <Link
          component="button"
          type="button"
          variant="body2"
          disabled={busy || lookingUp || !city}
          onClick={() => void submit(null)}
        >
          Save only the city
        </Link>
      </Typography>
    </Stack>
  )
}

function streetAddress({ delivery_address: address }: Profile): Address | null {
  return address && address.label !== NO_STREET_LABEL ? address : null
}
