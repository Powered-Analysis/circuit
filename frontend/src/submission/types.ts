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

/** Stream A `report` event payload — precise type owned by the report module (C12). */
export type { ReportPayload } from '../report/types'

/** GET /api/rate-limit response (`app/db/repos/rate_limits.py::RateLimitStatus`). */
export interface RateLimitStatus {
  limit: number
  used: number
  remaining: number
  resets_at: string
}
