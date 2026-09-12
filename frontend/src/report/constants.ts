import type { Finding, ReviewerCategory, ReviewNoticeCode, Severity, Verdict } from './types'

// Two of these don't derive from a naive title-case of the enum value
// (dgp, size_and_variance) — always go through this map rather than
// transforming the enum string.
export const CATEGORY_LABELS: Record<ReviewerCategory, string> = {
  measurement: 'Measurement',
  dgp: 'DGP (Data Generating Process)',
  causality: 'Causality',
  size_and_variance: 'Size and Variance',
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

// PRD 10 § Report UI (lines 90–92): copy is rendered verbatim, including the
// literal "(s)" — no dynamic singular/plural, consistent with `verdictSubhead`.
/** Verbatim per-verdict "why this verdict" subtext (PRD 10 § Report UI, PRD 3). */
export function verdictSubtext(verdict: Verdict, findings: Finding[]): string | null {
  switch (verdict) {
    case 'walk_away':
      return 'At least one Critical finding cannot be fixed by revising the analysis.'
    case 'needs_revision': {
      const criticalCount = findings.filter((finding) => finding.severity === 'critical').length
      return `The reviewers identified ${criticalCount} Critical finding(s), all fixable — revise your analysis before acting on it.`
    }
    case 'good_to_go': {
      const total = findings.length
      if (total === 0) return null
      return `No Critical findings — the ${total} finding(s) below are worth reviewing but don't block use.`
    }
  }
}

/** Verbatim outcome-state headlines (PRD 10 § Per-category outcome states, PRD 3). */
export function insufficientInformationHeadline(categoryLabel: string): string {
  return `${categoryLabel} could not be evaluated — not enough information`
}

export function technicalFailureHeadline(categoryLabel: string): string {
  return `${categoryLabel} review could not be completed — a technical error occurred`
}

/** Verbatim canonical copy (PRD 4a Step 2a) — the frontend renders, does not reword. */
export const REVIEW_NOTICE_COPY: Record<ReviewNoticeCode, string> = {
  english_portion_only:
    "Only the English portion of this submission was reviewed. Circuit reviews analyses in English only, so content in other languages was set aside and isn't reflected in these findings.",
}

export const RESUBMIT_LABEL = 'Resubmit for review'

export const WHAT_DID_CIRCUIT_CHECK_HEADING = 'What did Circuit check?'
