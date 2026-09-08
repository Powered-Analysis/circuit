import { useState } from 'react'

import { apiUrl, getAuthHeaders } from '../lib/api'
import { SEVERITY_LABELS, VERDICT_LABELS } from '../report/constants'
import type { Severity, Verdict } from '../report/types'
import { useReportHistory } from './useReportHistory'
import type { ReportSummaryItem } from './types'

const HISTORY_FETCH_ERROR_MESSAGE = "Couldn't load your report history — try again."
const HISTORY_EMPTY_MESSAGE = "You haven't run any reviews yet."
const OPEN_REPORT_ERROR_MESSAGE =
  "Couldn't open this report — your session may have expired. Refresh and try again."
const OPENING_REPORT_MESSAGE = 'Opening your report…'

// Mirrors the palette in ReportSummary.tsx's VERDICT_STYLES, kept as its own
// map since this badge is compact list chrome rather than a full summary card.
const VERDICT_BADGE_STYLES: Record<Verdict, string> = {
  usable: 'border-slate-200 bg-slate-50 text-slate-700',
  needs_revision: 'border-amber-200 bg-amber-50 text-amber-800',
  walk_away: 'border-red-200 bg-red-50 text-red-800',
}

const SEVERITY_BADGE_STYLES: Record<Severity, string> = {
  critical: 'bg-red-50 text-red-700',
  standard: 'bg-amber-50 text-amber-800',
}

const submittedAtFormatter = new Intl.DateTimeFormat(undefined, {
  dateStyle: 'medium',
  timeStyle: 'short',
})

function formatSubmittedAt(iso: string): string {
  return submittedAtFormatter.format(new Date(iso))
}

/**
 * Fetches the stored report page with the standard auth header and hands it to
 * a new tab — rather than linking to `/r/{id}?access_token=…`. The permalink is
 * meant to be a stable, later-reachable link (PRD 10 § Report Recovery), so a
 * short-lived token must not live in the URL the user sees or bookmarks; and a
 * fetch lets an expired/revoked session surface as the in-app error below
 * instead of a raw backend response ("never raw codes, never blank screens").
 */
async function openStoredReport(permalink: string): Promise<boolean> {
  // Open synchronously inside the click gesture so the browser treats it as
  // user-initiated (not a blocked popup); fill it once the fetch resolves.
  const tab = window.open('', '_blank')
  if (!tab) return false
  tab.opener = null
  tab.document.write(OPENING_REPORT_MESSAGE)

  try {
    const headers = await getAuthHeaders()
    const response = await fetch(apiUrl(permalink), { headers })
    if (!response.ok) {
      tab.close()
      return false
    }
    const html = await response.text()
    tab.document.open()
    tab.document.write(html)
    tab.document.close()
    return true
  } catch {
    tab.close()
    return false
  }
}

interface HistoryItemProps {
  report: ReportSummaryItem
}

function HistoryItem({ report }: HistoryItemProps) {
  const [opening, setOpening] = useState(false)
  const [failed, setFailed] = useState(false)
  const submittedLabel = formatSubmittedAt(report.submitted_at)
  const verdictLabel = VERDICT_LABELS[report.verdict]

  async function openReport() {
    setFailed(false)
    setOpening(true)
    const ok = await openStoredReport(report.permalink)
    setOpening(false)
    if (!ok) setFailed(true)
  }

  return (
    <li className="rounded-lg border border-slate-200 bg-white">
      <button
        type="button"
        onClick={() => void openReport()}
        disabled={opening}
        aria-label={`Open report from ${submittedLabel}, verdict ${verdictLabel}`}
        className="flex w-full flex-wrap items-center gap-3 rounded-lg p-4 text-left transition-colors hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500 disabled:opacity-60"
      >
        <span
          className={`inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-semibold ${VERDICT_BADGE_STYLES[report.verdict]}`}
        >
          {verdictLabel}
        </span>
        <span className="text-sm font-medium text-slate-900">{submittedLabel}</span>
        <span className="text-xs text-slate-500">
          {report.finding_count} finding{report.finding_count === 1 ? '' : 's'}
        </span>
        {report.highest_severity && (
          <span
            className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${SEVERITY_BADGE_STYLES[report.highest_severity]}`}
          >
            {SEVERITY_LABELS[report.highest_severity]}
          </span>
        )}
      </button>
      {failed && (
        <p role="alert" className="px-4 pb-3 text-xs text-red-600">
          {OPEN_REPORT_ERROR_MESSAGE}
        </p>
      )}
    </li>
  )
}

/**
 * In-account submission history (PRD 10 § Report Recovery, XC-10) — a light
 * list of prior reports, each opening its stored read-only page in a new tab
 * so recovery doesn't disturb whatever the user is doing in the live app.
 */
export function HistoryView() {
  const { status, reports, refetch } = useReportHistory()

  if (status === 'loading') {
    return (
      <div role="status" aria-live="polite" className="mx-auto max-w-3xl px-6 py-16 text-center text-sm text-slate-500">
        Loading your reports…
      </div>
    )
  }

  if (status === 'error') {
    return (
      <div role="alert" className="mx-auto max-w-3xl px-6 py-16 text-center">
        <p className="text-sm text-slate-600">{HISTORY_FETCH_ERROR_MESSAGE}</p>
        <button
          type="button"
          onClick={() => void refetch()}
          className="mt-4 rounded-md border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
        >
          Try again
        </button>
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-3xl px-6 py-10">
      <h2 className="text-lg font-semibold text-slate-900">Your reports</h2>
      {reports.length === 0 ? (
        <p className="mt-6 text-sm text-slate-500">{HISTORY_EMPTY_MESSAGE}</p>
      ) : (
        <ul className="mt-6 space-y-3">
          {reports.map((report) => (
            <HistoryItem key={report.request_id} report={report} />
          ))}
        </ul>
      )}
    </div>
  )
}
