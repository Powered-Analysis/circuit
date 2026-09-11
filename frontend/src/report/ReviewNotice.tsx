import { REVIEW_NOTICE_COPY } from './constants'
import type { ReviewNoticeCode } from './types'

interface ReviewNoticeProps {
  notices: ReviewNoticeCode[]
}

/**
 * Non-blocking, informational transparency signal (PRD 4a / PRD 10) rendered at
 * the top of the report, above the report-level summary. Calm/informational —
 * distinct from both the verdict's amber/red states and the italic disclaimer;
 * never styled as an error.
 */
export function ReviewNotice({ notices }: ReviewNoticeProps) {
  if (notices.length === 0) return null

  return (
    <div className="mb-6 space-y-3">
      {notices.map((notice) => (
        <div
          key={notice}
          role="note"
          className="rounded-lg border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-900"
        >
          {REVIEW_NOTICE_COPY[notice]}
        </div>
      ))}
    </div>
  )
}
