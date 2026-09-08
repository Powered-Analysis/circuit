import { useCallback, useEffect, useState } from 'react'

import { apiUrl, getAuthHeaders } from '../lib/api'
import type { ReportSummaryItem } from './types'

export type ReportHistoryStatus = 'loading' | 'loaded' | 'error'

export interface UseReportHistoryResult {
  status: ReportHistoryStatus
  reports: ReportSummaryItem[]
  refetch: () => Promise<void>
}

/**
 * GET /api/reports, fetched on mount (PRD 10 § Report Recovery — in-account
 * submission history). Unlike `useRateLimit` (which degrades silently since
 * the rate-limit badge is optional chrome), a failed fetch here surfaces as
 * its own `error` status so the view can render a real error state rather
 * than a blank list — PRD 10's "never a blank screen" requirement.
 */
export function useReportHistory(): UseReportHistoryResult {
  const [status, setStatus] = useState<ReportHistoryStatus>('loading')
  const [reports, setReports] = useState<ReportSummaryItem[]>([])

  const refetch = useCallback(async () => {
    setStatus('loading')
    try {
      const headers = await getAuthHeaders()
      const response = await fetch(apiUrl('/api/reports'), { headers })
      if (!response.ok) {
        setStatus('error')
        return
      }
      setReports((await response.json()) as ReportSummaryItem[])
      setStatus('loaded')
    } catch {
      setStatus('error')
    }
  }, [])

  useEffect(() => {
    void refetch()
  }, [refetch])

  return { status, reports, refetch }
}
