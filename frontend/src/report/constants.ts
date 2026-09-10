import type { ReviewerCategory, Severity, Verdict } from './types'

// Two of these don't derive from a naive title-case of the enum value
// (correlation_causation, small_sample_high_variance) — always go through
// this map rather than transforming the enum string.
export const CATEGORY_LABELS: Record<ReviewerCategory, string> = {
  measurement: 'Measurement',
  selection_bias: 'Selection Bias',
  correlation_causation: 'Correlation vs. Causation',
  small_sample_high_variance: 'Small Sample Size / High Variance',
  missing_data: 'Missing Data',
  outliers: 'Outliers',
  data_visualization: 'Data Visualization',
}

export const VERDICT_LABELS: Record<Verdict, string> = {
  good_to_go: 'Good to Go',
  needs_revision: 'Needs Revision',
  walk_away: 'Walk Away',
}

export const SEVERITY_LABELS: Record<Severity, string> = {
  critical: 'Critical',
  standard: 'Standard',
}

export const SEVERITY_TIER_HEADINGS: Record<Severity, string> = {
  critical: 'Critical findings',
  standard: 'Standard findings',
}

const ZERO_FINDING_USABLE_SUBHEAD =
  "We didn't find any major problems in this analysis. That's not a guarantee it's perfect, but nothing we check for stood out."

/** Verbatim per-verdict subhead copy (PRD 10 § Report UI, PRD 3). */
export function verdictSubhead(verdict: Verdict, findingCount: number): string {
  switch (verdict) {
    case 'walk_away':
      return 'Structural flaw — do not act on this analysis.'
    case 'needs_revision':
      return `${findingCount} findings require attention before use.`
    case 'good_to_go':
      return findingCount === 0 ? ZERO_FINDING_USABLE_SUBHEAD : 'Proceed — review findings below.'
  }
}

/** Verbatim outcome-state headlines (PRD 10 § Per-category outcome states, PRD 3). */
export function insufficientInformationHeadline(categoryLabel: string): string {
  return `${categoryLabel} could not be evaluated — not enough information`
}

export function technicalFailureHeadline(categoryLabel: string): string {
  return `${categoryLabel} review could not be completed — a technical error occurred`
}

export const RESUBMIT_LABEL = 'Resubmit for review'

export const WHAT_DID_CIRCUIT_CHECK_HEADING = 'What did Circuit check?'
