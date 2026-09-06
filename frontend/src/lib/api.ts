import { supabase } from './supabase'

/** Relative (same-origin) by default — set for local dev against a separate backend port. */
export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? ''

export function apiUrl(path: string): string {
  return `${API_BASE_URL}${path}`
}

/**
 * Every backend call carries the Supabase access token as `Authorization: Bearer <token>`.
 * When Supabase isn't configured, no header is sent — the backend's AUTH_DEV_BYPASS path
 * handles unauthenticated local dev.
 */
export async function getAuthHeaders(): Promise<HeadersInit> {
  if (!supabase) return {}
  const { data } = await supabase.auth.getSession()
  const token = data.session?.access_token
  return token ? { Authorization: `Bearer ${token}` } : {}
}

/** Best-effort extraction of FastAPI's `{"detail": "..."}` error body. */
export async function readErrorDetail(response: Response): Promise<string | null> {
  try {
    const body: unknown = await response.json()
    if (body && typeof body === 'object' && 'detail' in body) {
      const detail = (body as { detail: unknown }).detail
      if (typeof detail === 'string') return detail
    }
  } catch {
    // Non-JSON or empty body — no detail to surface.
  }
  return null
}
