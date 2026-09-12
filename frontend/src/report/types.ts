/** Mirrors `backend/app/models/output.py::ReviewerCategory`. */
export type ReviewerCategory =
  | 'measurement'
  | 'dgp'
  | 'causality'
  | 'size_and_variance'
  | 'missing_data'
  | 'outliers'
  | 'data_visualization'

/** Mirrors `backend/app/models/output.py::Severity`. */
export type Severity = 'critical' | 'standard'

/** Mirrors `backend/app/models/output.py::Verdict`. */
export type Verdict = 'good_to_go' | 'needs_revision' | 'walk_away'

/** `reviewer_log.status` values that surface as the "technical failure" outcome state (PRD 3). */
export type UnavailableReason = 'timeout' | 'api_error' | 'schema_error'

/**
 * Mirrors `backend/app/models/output.py::ReviewNotice`. Named `...Code` (not
 * `ReviewNotice`) to avoid colliding with the `ReviewNotice` component.
 */
export type ReviewNoticeCode = 'english_portion_only'

/** Mirrors `backend/app/models/output.py::Finding`. */
export interface Finding {
  error_category: ReviewerCategory
  severity: Severity
  title: string
  remediation_outlook: string
  not_fixable: boolean
  evidence: string
  explanation: string
  next_step: string
}

/** Mirrors `backend/app/models/output.py::UnavailableCategory`. */
export interface UnavailableCategory {
  category: ReviewerCategory
  reason: UnavailableReason | string
}

export interface ReportBody {
  /** PRD 3 Finding List — the authoritative flat render order, already globally sorted. */
  findings: Finding[]
  /**
   * Per-category findings, same sort as `findings` within each category. Only
   * categories that ran and returned (status `success`/`no_findings`) appear
   * here — a present key with an empty array is the "no finding" clean-pass
   * state. Inconclusive/unavailable categories are surfaced separately below.
   */
  findings_by_category: Partial<Record<ReviewerCategory, Finding[]>>
}

/** Stream A `report` event payload (`app/dispatcher/dispatcher.py`, ~line 469). */
export interface ReportPayload {
  session_id: string
  request_id: string
  verdict: Verdict
  finding_count: number
  highest_severity: Severity | null
  unavailable_categories: UnavailableCategory[]
  inconclusive_categories: ReviewerCategory[]
  review_notices: ReviewNoticeCode[]
  report: ReportBody
  permalink: string | null
  disclaimer: string
}
