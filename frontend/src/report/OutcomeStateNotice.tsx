import {
  CATEGORY_LABELS,
  INSUFFICIENT_INFORMATION_SUBTEXT,
  RESUBMIT_LABEL,
  TECHNICAL_FAILURE_SUBTEXT,
  insufficientInformationHeadline,
  technicalFailureHeadline,
} from './constants'
import type { ReviewerCategory } from './types'

interface OutcomeStateNoticeProps {
  category: ReviewerCategory
  kind: 'inconclusive' | 'unavailable'
  /** Technical failures get a resubmit affordance; insufficient-information notices never do (PRD 3). */
  onResubmit?: () => void
}

/**
 * Renders one of the two de-emphasized per-category outcome states — PRD 3's
 * "insufficient information" and "technical failure" — at the bottom of the
 * report. The third state, a clean pass, is rendered by `WhatDidCircuitCheck`
 * instead, per PRD 10.
 */
export function OutcomeStateNotice({ category, kind, onResubmit }: OutcomeStateNoticeProps) {
  const label = CATEGORY_LABELS[category]
  const headline =
    kind === 'inconclusive' ? insufficientInformationHeadline(label) : technicalFailureHeadline(label)
  const subtext = kind === 'inconclusive' ? INSUFFICIENT_INFORMATION_SUBTEXT : TECHNICAL_FAILURE_SUBTEXT

  return (
    <div role="note" className="rounded-md border border-slate-200 bg-slate-50 px-4 py-3">
      <p className="text-sm font-medium text-slate-600">{headline}</p>
      <p className="mt-1 text-xs text-slate-500">{subtext}</p>
      {kind === 'unavailable' && onResubmit && (
        <button
          type="button"
          onClick={onResubmit}
          className="mt-3 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
        >
          {RESUBMIT_LABEL}
        </button>
      )}
    </div>
  )
}
