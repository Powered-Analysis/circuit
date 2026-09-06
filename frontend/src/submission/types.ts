export type AttachmentType = 'figure' | 'report'

export interface PendingAttachment {
  id: string
  file: File
  attachmentType: AttachmentType
  /** MIME type resolved client-side (from File.type, or the extension fallback when the browser reports none). */
  mimeType: string
}

export interface FileRejection {
  id: string
  filename: string
  reason: string
}

export type SubmissionPhase = 'form' | 'loading' | 'complete'

export type SubmissionErrorKind = 'gate1' | 'rate_limited' | 'context_rejected' | 'retryable'

export interface SubmissionErrorState {
  kind: SubmissionErrorKind
  message: string
}

/** Stream A `progress` event payload (`app/dispatcher/dispatcher.py`). */
export interface ProgressPayload {
  step: number
  total: number
  phase: 'context' | 'critique'
  category: string | null
  status: string
}

/**
 * Stream A `report` event payload. Kept loosely typed for the parts that are
 * out of scope for C11 (rendered in a later cycle) — only the fields this
 * cycle's completion placeholder actually reads are given precise types.
 */
export interface ReportPayload {
  session_id: string
  request_id: string
  verdict: string
  finding_count: number
  highest_severity: string | null
  unavailable_categories: unknown[]
  inconclusive_categories: string[]
  report: unknown
  permalink: string | null
  disclaimer: string
}

/** GET /api/rate-limit response (`app/db/repos/rate_limits.py::RateLimitStatus`). */
export interface RateLimitStatus {
  limit: number
  used: number
  remaining: number
  resets_at: string
}
