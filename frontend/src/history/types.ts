import type { Severity, Verdict } from '../report/types'

/** Mirrors `backend/app/api/reports.py::ReportSummary`. */
export interface ReportSummaryItem {
  request_id: string
  submitted_at: string
  verdict: Verdict
  finding_count: number
  highest_severity: Severity | null
  permalink: string
}
