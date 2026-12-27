import type { Profile, ProfileUpdate } from '../types/account'
import { apiRequest } from './client'

export function fetchProfile(signal?: AbortSignal): Promise<Profile> {
  return apiRequest('/api/profile', { signal })
}

export interface AddressSuggestion {
  city: string
  line1: string | null
  line2: string | null
  pincode: string | null
}

export interface AddressSearchResult extends AddressSuggestion {
  lat: number
  lng: number
}

export function lookupAddress(
  pin: { lat: number; lng: number },
  signal: AbortSignal,
): Promise<AddressSuggestion> {
  return apiRequest('/api/profile/address-lookup', { method: 'POST', body: pin, signal })
}

export function searchAddress(
  query: string,
  city: string | undefined,
  signal: AbortSignal,
): Promise<AddressSearchResult[]> {
  return apiRequest('/api/profile/address-search', {
    method: 'POST',
    body: { query, ...(city ? { city } : {}) },
    signal,
    timeoutMs: 8_000,
  })
}

export function updateProfile(changes: ProfileUpdate): Promise<Profile> {
  return apiRequest('/api/profile', { method: 'PATCH', body: changes })
}
