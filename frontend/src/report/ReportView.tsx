import { ChatPanel } from '../chat/ChatPanel'
import { SEVERITY_TIER_HEADINGS } from './constants'
import { FindingCard } from './FindingCard'
import { OutcomeStateNotice } from './OutcomeStateNotice'
import { ReportSummary } from './ReportSummary'
import { bySeverityTier, cleanPassCategories, withCategoryIndex } from './utils'
import { WhatDidCircuitCheck } from './WhatDidCircuitCheck'
import type { ReportPayload } from './types'

interface ReportViewProps {
  report: ReportPayload
  /** Technical-failure notices' resubmit affordance — re-runs the same submission. */
  onResubmit: () => void
  onStartNewReview: () => void
}

export function ReportView({ report, onResubmit, onStartNewReview }: ReportViewProps) {
  const tiers = bySeverityTier(withCategoryIndex(report.report.findings))
  const cleanPasses = cleanPassCategories(report.report.findings_by_category)
  const hasOutcomeNotices = report.inconclusive_categories.length > 0 || report.unavailable_categories.length > 0

  return (
    <div className="mx-auto max-w-2xl px-6 py-10">
      <ReportSummary
        verdict={report.verdict}
        findingCount={report.finding_count}
        findings={report.report.findings}
        disclaimer={report.disclaimer}
      />

      {(['critical', 'standard'] as const).map((severity) => {
        const entries = tiers[severity]
        if (entries.length === 0) return null
        return (
          <section key={severity} className="mt-8" aria-labelledby={`${severity}-findings-heading`}>
            <h2
              id={`${severity}-findings-heading`}
              className="text-xs font-semibold uppercase tracking-wide text-slate-500"
            >
              {SEVERITY_TIER_HEADINGS[severity]}
            </h2>
            <div className="mt-3 space-y-4">
              {entries.map(({ finding, categoryIndex }) => (
                <FindingCard
                  key={`${finding.error_category}-${categoryIndex}`}
                  finding={finding}
                  requestId={report.request_id}
                  categoryIndex={categoryIndex}
                />
              ))}
            </div>
          </section>
        )
      })}

      {cleanPasses.length > 0 && <WhatDidCircuitCheck categories={cleanPasses} />}

      {hasOutcomeNotices && (
        <section className="mt-8 space-y-3" aria-labelledby="category-outcomes-heading">
          <h2 id="category-outcomes-heading" className="text-xs font-semibold uppercase tracking-wide text-slate-400">
            Category outcomes
          </h2>
          {report.inconclusive_categories.map((category) => (
            <OutcomeStateNotice key={category} kind="inconclusive" category={category} />
          ))}
          {report.unavailable_categories.map((unavailable) => (
            <OutcomeStateNotice
              key={unavailable.category}
              kind="unavailable"
              category={unavailable.category}
              onResubmit={onResubmit}
            />
          ))}
        </section>
      )}

      <ChatPanel sessionId={report.session_id} requestId={report.request_id} />

      <div className="mt-10 flex justify-center">
        <button
          type="button"
          onClick={onStartNewReview}
          className="rounded-md bg-slate-900 px-4 py-2 text-sm font-semibold text-white transition-opacity hover:opacity-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
        >
          Start a new review
        </button>
      </div>
    </div>
  )
}
