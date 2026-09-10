import { useId, useState } from 'react'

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
const SHARE_ERROR_MESSAGE = "Couldn't create a public link — try again."
const SHARE_DISCLOSURE = 'Anyone with this link can view this report.'

// Mirrors the palette in ReportSummary.tsx's VERDICT_STYLES, kept as its own
// map since this badge is compact list chrome rather than a full summary card.
const VERDICT_BADGE_STYLES: Record<Verdict, string> = {
  good_to_go: 'border-slate-200 bg-slate-50 text-slate-700',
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

/**
 * Turns the backend's relative share path (`/s/{slug}`) into the absolute,
 * secret-free URL a user copies and hands to someone else. `apiUrl` prepends
 * `VITE_API_BASE_URL` when the frontend runs against a separate backend port
 * (local dev); resolving against `window.location.origin` makes the result
 * absolute in every deployment, same-origin or not.
 */
function absoluteShareUrl(sharePath: string): string {
  return new URL(apiUrl(sharePath), window.location.origin).href
}

interface HistoryItemProps {
  report: ReportSummaryItem
}

function HistoryItem({ report }: HistoryItemProps) {
  const [opening, setOpening] = useState(false)
  const [failed, setFailed] = useState(false)
  // Public share link (PRD 10 § Report Recovery, Nicky canonical decision on
  // PR #128): minted on demand, so null until the owner asks for it.
  const [shareUrl, setShareUrl] = useState<string | null>(report.share_url)
  const [sharing, setSharing] = useState(false)
  const [shareError, setShareError] = useState(false)
  const [revealed, setRevealed] = useState(false)
  const [copied, setCopied] = useState(false)
  const linkFieldId = useId()
  const submittedLabel = formatSubmittedAt(report.submitted_at)
  const verdictLabel = VERDICT_LABELS[report.verdict]

  async function openReport() {
    setFailed(false)
    setOpening(true)
    const ok = await openStoredReport(report.permalink)
    setOpening(false)
    if (!ok) setFailed(true)
  }

  async function createShareLink() {
    setShareError(false)
    setSharing(true)
    try {
      const headers = await getAuthHeaders()
      const response = await fetch(apiUrl(`/api/reports/${report.request_id}/share`), {
        method: 'POST',
        headers,
      })
      if (!response.ok) {
        setShareError(true)
        return
      }
      const data = (await response.json()) as { share_url: string }
      setShareUrl(data.share_url)
      setRevealed(true)
    } catch {
      setShareError(true)
    } finally {
      setSharing(false)
    }
  }

  async function copyLink() {
    if (!shareUrl) return
    try {
      await navigator.clipboard.writeText(absoluteShareUrl(shareUrl))
      setCopied(true)
    } catch {
      // Clipboard blocked/unavailable — the field stays selectable to copy by hand.
    }
  }

  return (
    <li className="rounded-lg border border-slate-200 bg-white">
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={() => void openReport()}
          disabled={opening}
          aria-label={`Open report from ${submittedLabel}, verdict ${verdictLabel}`}
          className="flex flex-1 flex-wrap items-center gap-3 rounded-l-lg p-4 text-left transition-colors hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500 disabled:opacity-60"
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
        {shareUrl === null ? (
          <button
            type="button"
            onClick={() => void createShareLink()}
            disabled={sharing}
            aria-label={`Create a public share link for the report from ${submittedLabel}`}
            className="mr-2 shrink-0 rounded-md border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500 disabled:opacity-60"
          >
            {sharing ? 'Creating link…' : 'Get public link'}
          </button>
        ) : (
          <button
            type="button"
            onClick={() => {
              setCopied(false)
              setRevealed((v) => !v)
            }}
            aria-expanded={revealed}
            aria-label={`Show the public share link for the report from ${submittedLabel}`}
            className="mr-2 shrink-0 rounded-md border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
          >
            Public link
          </button>
        )}
      </div>
      {shareError && (
        <p role="alert" className="px-4 pb-3 text-xs text-red-600">
          {SHARE_ERROR_MESSAGE}
        </p>
      )}
      {revealed && shareUrl && (
        <div className="border-t border-slate-100 px-4 py-3">
          <label htmlFor={linkFieldId} className="sr-only">
            Public link to this report
          </label>
          <div className="flex items-center gap-2">
            <input
              id={linkFieldId}
              type="text"
              readOnly
              value={absoluteShareUrl(shareUrl)}
              onFocus={(e) => e.currentTarget.select()}
              className="min-w-0 flex-1 rounded-md border border-slate-300 bg-slate-50 px-2 py-1 text-xs text-slate-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
            />
            <button
              type="button"
              onClick={() => void copyLink()}
              className="shrink-0 rounded-md border border-slate-300 px-3 py-1 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
            >
              Copy
            </button>
          </div>
          <p className="mt-1.5 text-xs text-slate-500">{SHARE_DISCLOSURE}</p>
          <p role="status" aria-live="polite" className="text-xs text-emerald-700">
            {copied ? 'Link copied.' : ''}
          </p>
        </div>
      )}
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
