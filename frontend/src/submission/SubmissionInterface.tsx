import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type ChangeEvent,
  type DragEvent,
  type FormEvent,
} from 'react'

import { AttachmentPreview } from './AttachmentPreview'
import {
  ACCEPTED_FIGURE_MIME_TYPES,
  ACCEPTED_REPORT_MIME_TYPES,
  MAX_ATTACHMENTS,
  MAX_PASTED_TEXT_CHARS,
} from './constants'
import { ExampleAnalysisCards } from './ExampleAnalysisCards'
import { PrivacyNotice } from './PrivacyDisclosure'
import type { FileRejection, PendingAttachment, RateLimitStatus, SubmissionErrorState } from './types'
import {
  formatBytes,
  formatRateLimitReached,
  formatRemainingCount,
  getSubmitBlockedReason,
  isOverCharLimit,
} from './validation'

const FILE_INPUT_ACCEPT = [...ACCEPTED_REPORT_MIME_TYPES, ...ACCEPTED_FIGURE_MIME_TYPES].join(',')

function FigureIcon() {
  return (
    <svg viewBox="0 0 20 20" aria-hidden="true" className="h-4 w-4 shrink-0 text-slate-400">
      <rect x="2" y="3" width="16" height="14" rx="1.5" fill="none" stroke="currentColor" strokeWidth="1.4" />
      <circle cx="7" cy="8" r="1.6" fill="currentColor" />
      <path d="M3 15l4.5-5 3.5 4 2-2.5L17 15" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" />
    </svg>
  )
}

function ReportIcon() {
  return (
    <svg viewBox="0 0 20 20" aria-hidden="true" className="h-4 w-4 shrink-0 text-slate-400">
      <path
        d="M5 2.5h7l3 3V17a.5.5 0 01-.5.5h-9a.5.5 0 01-.5-.5V3a.5.5 0 01.5-.5z"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinejoin="round"
      />
      <path d="M7 9h6M7 12h6M7 15h3.5" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" />
    </svg>
  )
}

interface SubmissionInterfaceProps {
  text: string
  onTextChange: (value: string) => void
  attachments: PendingAttachment[]
  onAddFiles: (files: FileList | File[]) => void
  onRemoveAttachment: (id: string) => void
  fileRejections: FileRejection[]
  onDismissFileRejection: (id: string) => void
  onLoadExample: (input: { text: string; figures: { filename: string; blob: Blob }[] }) => void
  submissionError: SubmissionErrorState | null
  onSubmit: () => void
  onResetForm: () => void
  privacyAcknowledged: boolean
  rateLimit: RateLimitStatus | null
}

export function SubmissionInterface({
  text,
  onTextChange,
  attachments,
  onAddFiles,
  onRemoveAttachment,
  fileRejections,
  onDismissFileRejection,
  onLoadExample,
  submissionError,
  onSubmit,
  onResetForm,
  privacyAcknowledged,
  rateLimit,
}: SubmissionInterfaceProps) {
  const [isDragOver, setIsDragOver] = useState(false)
  const [previewAttachment, setPreviewAttachment] = useState<PendingAttachment | null>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)

  // Re-render each minute so the reset countdown (PRD 8) stays live while the page sits open.
  const [, forceTick] = useState(0)
  useEffect(() => {
    if (!rateLimit) return
    const id = window.setInterval(() => forceTick((t) => t + 1), 60_000)
    return () => window.clearInterval(id)
  }, [rateLimit])

  const overCharLimit = isOverCharLimit(text)
  const totalAttachmentBytes = attachments.reduce((sum, a) => sum + a.file.size, 0)
  const atRateLimit = rateLimit != null && rateLimit.remaining <= 0

  const blockedReason = useMemo(
    () =>
      getSubmitBlockedReason({
        text,
        attachmentCount: attachments.length,
        privacyAcknowledged,
      }),
    [text, attachments.length, privacyAcknowledged],
  )

  function handleDragOver(event: DragEvent<HTMLDivElement>) {
    event.preventDefault()
    setIsDragOver(true)
  }

  function handleDragLeave(event: DragEvent<HTMLDivElement>) {
    event.preventDefault()
    setIsDragOver(false)
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault()
    setIsDragOver(false)
    if (event.dataTransfer.files.length > 0) {
      onAddFiles(event.dataTransfer.files)
    }
  }

  function handleFileInputChange(event: ChangeEvent<HTMLInputElement>) {
    if (event.target.files && event.target.files.length > 0) {
      onAddFiles(event.target.files)
    }
    event.target.value = ''
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (blockedReason || atRateLimit) return
    onSubmit()
  }

  const showRateLimitBadge = rateLimit != null && rateLimit.remaining <= 5

  return (
    <div className="mx-auto max-w-2xl px-6 py-10">
      <h2 className="text-lg font-semibold text-slate-900">Submit an analysis for review</h2>
      <p className="mt-1 text-sm text-slate-500">
        Paste the AI's written conclusions or interpretation — not the raw data — and Circuit will
        critique it for common analytical errors.
      </p>

      <ExampleAnalysisCards onLoadExample={onLoadExample} />

      <form className="mt-6" onSubmit={handleSubmit} noValidate>
        <div
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
          className={`rounded-lg border-2 border-dashed p-1 transition-colors ${
            isDragOver ? 'border-slate-500 bg-slate-100' : 'border-slate-200 bg-white'
          }`}
        >
          <label htmlFor="analysis-text" className="sr-only">
            Paste your analysis
          </label>
          <textarea
            id="analysis-text"
            autoFocus
            value={text}
            onChange={(event) => onTextChange(event.target.value)}
            placeholder="Paste the AI-generated analysis you want reviewed — its written conclusions, not the underlying raw data…"
            aria-invalid={overCharLimit}
            aria-describedby="analysis-char-count"
            className="h-56 w-full resize-y rounded-md border-0 bg-transparent p-3 text-sm text-slate-900 focus:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
          />
        </div>

        <div className="mt-2 flex items-center justify-between text-xs">
          <span
            id="analysis-char-count"
            className={overCharLimit ? 'font-medium text-red-600' : 'text-slate-500'}
          >
            {text.length.toLocaleString()} / {MAX_PASTED_TEXT_CHARS.toLocaleString()}
          </span>
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            className="rounded-md border border-slate-300 px-3 py-1.5 font-medium text-slate-700 transition-colors hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
          >
            Upload files
          </button>
          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept={FILE_INPUT_ACCEPT}
            onChange={handleFileInputChange}
            className="sr-only"
            aria-label="Upload files"
          />
        </div>

        {overCharLimit && (
          <p role="alert" className="mt-1 text-xs text-red-600">
            Your pasted text is over the {MAX_PASTED_TEXT_CHARS.toLocaleString()}-character limit —
            trim it before submitting.
          </p>
        )}

        <p className="mt-2 text-xs text-slate-500">
          Drag files onto the text area, or use Upload. Up to {MAX_ATTACHMENTS} files — documents up
          to 10 MB, figures up to 4 MB.
        </p>

        {attachments.length > 0 && (
          <div className="mt-3">
            <ul className="flex flex-wrap gap-2">
              {attachments.map((attachment) => (
                <li
                  key={attachment.id}
                  className="flex items-center gap-2 rounded-full border border-slate-200 bg-slate-50 py-1 pl-3 pr-1 text-xs text-slate-700"
                >
                  {attachment.attachmentType === 'figure' ? (
                    <button
                      type="button"
                      onClick={() => setPreviewAttachment(attachment)}
                      aria-label={`Preview ${attachment.file.name}`}
                      className="flex min-w-0 items-center gap-2 rounded-sm text-slate-700 hover:text-slate-900 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
                    >
                      <FigureIcon />
                      <span className="max-w-[12rem] truncate">{attachment.file.name}</span>
                    </button>
                  ) : (
                    <>
                      <ReportIcon />
                      <span className="max-w-[12rem] truncate">{attachment.file.name}</span>
                    </>
                  )}
                  <span className="text-slate-500">{formatBytes(attachment.file.size)}</span>
                  <button
                    type="button"
                    onClick={() => onRemoveAttachment(attachment.id)}
                    aria-label={`Remove ${attachment.file.name}`}
                    className="ml-1 flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-slate-500 hover:bg-slate-200 hover:text-slate-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
                  >
                    ✕
                  </button>
                </li>
              ))}
            </ul>
            <p className="mt-1 text-xs text-slate-500">
              {attachments.length} of {MAX_ATTACHMENTS} files · {formatBytes(totalAttachmentBytes)} total
            </p>
          </div>
        )}

        {fileRejections.length > 0 && (
          <ul className="mt-3 space-y-1">
            {fileRejections.map((rejection) => (
              <li
                key={rejection.id}
                role="alert"
                className="flex items-start justify-between gap-2 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700"
              >
                <span>{rejection.reason}</span>
                <button
                  type="button"
                  onClick={() => onDismissFileRejection(rejection.id)}
                  aria-label={`Dismiss message about ${rejection.filename}`}
                  className="shrink-0 text-red-500 hover:text-red-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-400"
                >
                  ✕
                </button>
              </li>
            ))}
          </ul>
        )}

        {submissionError && (
          <div role="alert" className="mt-4 rounded-md border border-red-200 bg-red-50 px-3 py-3 text-sm text-red-700">
            <p>{submissionError.message}</p>
            {submissionError.kind === 'context_rejected' && (
              <button
                type="button"
                onClick={onResetForm}
                className="mt-2 rounded-md border border-red-300 bg-white px-3 py-1.5 text-xs font-medium text-red-700 hover:bg-red-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-400"
              >
                Clear and start over
              </button>
            )}
            {submissionError.kind === 'retryable' && (
              <button
                type="button"
                onClick={onSubmit}
                className="mt-2 rounded-md border border-red-300 bg-white px-3 py-1.5 text-xs font-medium text-red-700 hover:bg-red-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-400"
              >
                Try again
              </button>
            )}
          </div>
        )}

        <div className="mt-6">
          <PrivacyNotice />
        </div>

        {atRateLimit && rateLimit && (
          <p
            role="alert"
            className="mt-4 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
          >
            {formatRateLimitReached(rateLimit.limit, rateLimit.resets_at)}
          </p>
        )}

        <div className="mt-4 flex items-center justify-between gap-4">
          <button
            type="submit"
            disabled={Boolean(blockedReason) || atRateLimit}
            className="rounded-md bg-slate-900 px-4 py-2 text-sm font-semibold text-white transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
          >
            Submit for review
          </button>

          {rateLimit && !atRateLimit && (
            <span
              className={`text-xs ${showRateLimitBadge ? 'font-medium text-amber-700' : 'text-slate-500'}`}
            >
              {formatRemainingCount(rateLimit.remaining, rateLimit.limit, rateLimit.resets_at)}
            </span>
          )}
        </div>

        {blockedReason && (
          <p role="status" className="mt-2 text-xs text-slate-500">
            {blockedReason}
          </p>
        )}
      </form>

      {previewAttachment && (
        <AttachmentPreview
          file={previewAttachment.file}
          filename={previewAttachment.file.name}
          onClose={() => setPreviewAttachment(null)}
        />
      )}
    </div>
  )
}
