import { useCallback, useEffect, useState } from 'react'

import { apiUrl, getAuthHeaders } from '../lib/api'
import type { RateLimitStatus } from './types'

export interface UseRateLimitResult {
  status: RateLimitStatus | null
  refetch: () => Promise<void>
}

/** GET /api/rate-limit on mount, refetched after each submission attempt settles (PRD 8). */
export function useRateLimit(): UseRateLimitResult {
  const [status, setStatus] = useState<RateLimitStatus | null>(null)

  const refetch = useCallback(async () => {
    try {
      const headers = await getAuthHeaders()
      const response = await fetch(apiUrl('/api/rate-limit'), { headers })
      if (!response.ok) {
        setStatus(null)
        return
      }
      setStatus((await response.json()) as RateLimitStatus)
    } catch {
      // Degrade gracefully — hide the indicator rather than block submission on it.
      setStatus(null)
    }
  }, [])

  useEffect(() => {
    void refetch()
  }, [refetch])

  return { status, refetch }
}
