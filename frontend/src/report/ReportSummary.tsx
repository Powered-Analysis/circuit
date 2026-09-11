import { VERDICT_LABELS, verdictSubhead, verdictSubtext } from './constants'
import { formatSeverityCountLabel } from './utils'
import type { Finding, Verdict } from './types'

interface ReportSummaryProps {
  verdict: Verdict
  findingCount: number
  findings: Finding[]
  disclaimer: string
}

const VERDICT_STYLES: Record<Verdict, { container: string; heading: string }> = {
  good_to_go: {
    container: 'rounded-lg border border-slate-200 bg-white p-6',
    heading: 'text-slate-900',
  },
  needs_revision: {
    container: 'rounded-lg border border-amber-200 bg-amber-50 p-6',
    heading: 'text-amber-900',
  },
  // Distinct treatment conveying gravity without alarmism (PRD 10 § Walk Away
  // treatment) — a firm border and heading color, no iconography or copy that
  // reads as an alert/error state.
  walk_away: {
    container: 'rounded-lg border border-red-200 bg-red-50 p-6',
    heading: 'text-red-900',
  },
}

export function ReportSummary({ verdict, findingCount, findings, disclaimer }: ReportSummaryProps) {
  const styles = VERDICT_STYLES[verdict]
  const severityLine = formatSeverityCountLabel(findings)
  const subtext = verdictSubtext(verdict, findings)

  return (
    <section aria-labelledby="report-verdict-heading" className={styles.container}>
      <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Verdict</p>
      <h1 id="report-verdict-heading" className={`mt-1 text-3xl font-bold ${styles.heading}`}>
        {VERDICT_LABELS[verdict]}
      </h1>
      <p className="mt-2 text-sm text-slate-700">{verdictSubhead(verdict, findingCount)}</p>
      {subtext && <p className="mt-1 text-sm text-slate-600">{subtext}</p>}
      {severityLine && <p className="mt-1 text-xs font-medium text-slate-500">{severityLine}</p>}
      <p className="mt-4 rounded-md border border-slate-200 bg-white/70 px-3 py-2 text-xs italic text-slate-600">
        {disclaimer}
      </p>
    </section>
  )
}
