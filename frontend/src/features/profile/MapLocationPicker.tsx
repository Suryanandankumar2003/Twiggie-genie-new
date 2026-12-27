import AddIcon from '@mui/icons-material/Add'
import CenterFocusStrongIcon from '@mui/icons-material/CenterFocusStrong'
import RemoveIcon from '@mui/icons-material/Remove'
import Box from '@mui/material/Box'
import IconButton from '@mui/material/IconButton'
import Tooltip from '@mui/material/Tooltip'
import { useEffect } from 'react'
import { MapContainer, TileLayer, useMap, useMapEvents } from 'react-leaflet'

import 'leaflet/dist/leaflet.css'

export interface MapCoordinate {
  lat: number
  lng: number
}

interface MapLocationPickerProps {
  center: MapCoordinate
  position: MapCoordinate | null
  onPick: (coordinate: MapCoordinate) => void
  onMoveEnd?: (coordinate: MapCoordinate) => void
}

export default function MapLocationPicker({ center, position, onMoveEnd }: MapLocationPickerProps) {
  return (
    <Box sx={{ position: 'relative', overflow: 'hidden', borderRadius: 3, boxShadow: 2 }}>
      <MapContainer
        center={[center.lat, center.lng]}
        zoom={position ? 16 : 12}
        minZoom={4}
        maxZoom={19}
        scrollWheelZoom
        zoomControl={false}
        style={{ height: 'min(58vh, 480px)', minHeight: 340, width: '100%' }}
        aria-label="Map for choosing a delivery location"
      >
        <TileLayer
          url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        />
        <CenterOnChange center={center} />
        <MapMovement onMoveEnd={onMoveEnd} />
        <MapControls center={center} />
      </MapContainer>
      <Box aria-hidden="true" sx={pinSx} />
      <Box sx={hintSx}>Move the map to place the pin</Box>
    </Box>
  )
}

function CenterOnChange({ center }: { center: MapCoordinate }) {
  const map = useMap()
  useEffect(() => {
    map.setView([center.lat, center.lng], map.getZoom(), { animate: true })
  }, [center, map])
  return null
}

function MapMovement({ onMoveEnd }: Pick<MapLocationPickerProps, 'onMoveEnd'>) {
  const map = useMap()
  useMapEvents({
    click: ({ latlng }) => map.setView(latlng, map.getZoom(), { animate: true }),
    moveend: () => {
      const point = map.getCenter()
      onMoveEnd?.({ lat: point.lat, lng: point.lng })
    },
  })
  return null
}

function MapControls({ center }: { center: MapCoordinate }) {
  const map = useMap()
  const sx = { bgcolor: 'background.paper', color: 'text.primary', boxShadow: 2, '&:hover': { bgcolor: 'background.paper' } }
  return (
    <Box sx={{ position: 'absolute', right: 12, top: 12, zIndex: 600, display: 'grid', gap: 0.75 }}>
      <Tooltip title="Zoom in" placement="left">
        <IconButton aria-label="Zoom in" size="small" onClick={() => map.zoomIn()} sx={sx}><AddIcon fontSize="small" /></IconButton>
      </Tooltip>
      <Tooltip title="Zoom out" placement="left">
        <IconButton aria-label="Zoom out" size="small" onClick={() => map.zoomOut()} sx={sx}><RemoveIcon fontSize="small" /></IconButton>
      </Tooltip>
      <Tooltip title="Recenter map" placement="left">
        <IconButton aria-label="Recenter map" size="small" onClick={() => map.setView([center.lat, center.lng], map.getZoom(), { animate: true })} sx={sx}>
          <CenterFocusStrongIcon fontSize="small" />
        </IconButton>
      </Tooltip>
    </Box>
  )
}

const pinSx = {
  position: 'absolute', left: '50%', top: '50%', zIndex: 500, width: 28, height: 38,
  transform: 'translate(-50%, -100%)', pointerEvents: 'none',
  '&::before': { content: '""', position: 'absolute', left: 4, top: 0, width: 20, height: 20, borderRadius: '50% 50% 50% 0', bgcolor: 'secondary.main', transform: 'rotate(-45deg)', boxShadow: 2 },
  '&::after': { content: '""', position: 'absolute', left: 10, top: 6, width: 8, height: 8, borderRadius: '50%', bgcolor: 'background.paper' },
}

const hintSx = {
  position: 'absolute', left: 12, bottom: 12, zIndex: 600, px: 1.25, py: 0.5,
  borderRadius: 2, bgcolor: 'rgba(255,255,255,.9)', color: 'text.primary', fontSize: 12,
  pointerEvents: 'none',
}
