import { useCallback, useRef, useState } from 'react'

import { apiUrl, getAuthHeaders, readErrorDetail } from '../lib/api'
import { readSseStream } from '../lib/sse'
import {
  GATE1_ERROR_CODES,
  GENERIC_REVIEW_ERROR_MESSAGE,
  GENERIC_SERVER_ERROR_MESSAGE,
  REJECTION_COPY,
} from './constants'
import type {
  FileRejection,
  PendingAttachment,
  ProgressPayload,
  ReportPayload,
  SubmissionErrorState,
  SubmissionPhase,
} from './types'
import { validateNewFile } from './validation'

interface UseSubmissionOptions {
  /** Called after every submission attempt settles (success, rejection, or error) — used to refresh the rate-limit indicator. */
  onSettled?: () => void
}

export interface UseSubmissionResult {
  text: string
  setText: (value: string) => void
  attachments: PendingAttachment[]
  addFiles: (files: FileList | File[]) => void
  removeAttachment: (id: string) => void
  fileRejections: FileRejection[]
  dismissFileRejection: (id: string) => void
  /** Replaces the current draft outright — see `ExampleAnalysisCards` (issue #280). */
  loadExample: (input: { text: string; figures: { filename: string; blob: Blob }[] }) => void
  phase: SubmissionPhase
  progress: ProgressPayload | null
  submissionError: SubmissionErrorState | null
  report: ReportPayload | null
  submit: () => Promise<void>
  /** Re-runs the exact submission behind the current report, so the report's technical-failure "resubmit" affordance stays correct even after "New review" blanked the live draft. */
  resubmit: () => Promise<void>
  resetForm: () => void
}

export function useSubmission(options: UseSubmissionOptions = {}): UseSubmissionResult {
  const { onSettled } = options

  const [text, setText] = useState('')
  const [attachments, setAttachments] = useState<PendingAttachment[]>([])
  const [fileRejections, setFileRejections] = useState<FileRejection[]>([])
  const [phase, setPhase] = useState<SubmissionPhase>('form')
  const [progress, setProgress] = useState<ProgressPayload | null>(null)
  const [submissionError, setSubmissionError] = useState<SubmissionErrorState | null>(null)
  const [report, setReport] = useState<ReportPayload | null>(null)
  const submittingRef = useRef(false)

  const addFiles = useCallback(
    (fileList: FileList | File[]) => {
      const incoming = Array.from(fileList)
      if (incoming.length === 0) return

      const nextAttachments = [...attachments]
      const rejections: FileRejection[] = []
      for (const file of incoming) {
        const validation = validateNewFile(file, nextAttachments.length)
        if (validation.ok) {
          nextAttachments.push({
            id: crypto.randomUUID(),
            file,
            attachmentType: validation.attachmentType,
            mimeType: validation.mimeType,
          })
        } else {
          rejections.push({ id: crypto.randomUUID(), filename: file.name, reason: validation.reason })
        }
      }

      setAttachments(nextAttachments)
      if (rejections.length > 0) {
        setFileRejections((current) => [...current, ...rejections])
      }
    },
    [attachments],
  )

  const removeAttachment = useCallback((id: string) => {
    setAttachments((current) => current.filter((attachment) => attachment.id !== id))
  }, [])

  const dismissFileRejection = useCallback((id: string) => {
    setFileRejections((current) => current.filter((rejection) => rejection.id !== id))
  }, [])

  const loadExample = useCallback((input: { text: string; figures: { filename: string; blob: Blob }[] }) => {
    setText(input.text)
    setAttachments(
      input.figures.map(({ filename, blob }) => ({
        id: crypto.randomUUID(),
        file: new File([blob], filename, { type: 'image/png' }),
        attachmentType: 'figure',
        mimeType: 'image/png',
      })),
    )
    setFileRejections([])
    setSubmissionError(null)
  }, [])

  const resetForm = useCallback(() => {
    setText('')
    setAttachments([])
    setFileRejections([])
    setSubmissionError(null)
    setProgress(null)
    setPhase('form')
    // why: the completed report is the "Current review" — per issue #283 it is
    // only replaced by a new successful submission (or lost when the page/session
    // tears down), never wiped by returning to the blank form.
  }, [])

  const lastSubmittedRef = useRef<{ text: string; attachments: PendingAttachment[] }>({
    text: '',
    attachments: [],
  })

  const runReview = useCallback(
    async (reviewText: string, reviewAttachments: PendingAttachment[]) => {
      if (submittingRef.current) return
      submittingRef.current = true
      setSubmissionError(null)
      setProgress(null)
      setPhase('loading')

      try {
        const headers = await getAuthHeaders()
        const form = new FormData()
        const trimmedText = reviewText.trim()
        if (trimmedText) form.append('text', trimmedText)
        for (const attachment of reviewAttachments) {
          // Rewrap so the resolved MIME type rides the multipart part's Content-Type.
          // A File whose browser-reported `.type` is empty (common for .md/.rtf) would
          // otherwise serialize as application/octet-stream and be rejected by the
          // server's Gate 1 — defeating the client-side classification we just did.
          const upload = new File([attachment.file], attachment.file.name, {
            type: attachment.mimeType,
          })
          form.append('files', upload, upload.name)
        }

        const response = await fetch(apiUrl('/api/submissions'), {
          method: 'POST',
          body: form,
          headers,
        })

        if (!response.ok) {
          const detail = await readErrorDetail(response)
          setSubmissionError({ kind: 'retryable', message: detail ?? GENERIC_SERVER_ERROR_MESSAGE })
          setPhase('form')
          return
        }

        for await (const { event, data } of readSseStream(response)) {
          if (event === 'progress') {
            setProgress(data as ProgressPayload)
          } else if (event === 'context_rejected') {
            const payload = data as { rejection_type: string; message: string }
            const copy = REJECTION_COPY[payload.rejection_type] ?? payload.message
            setSubmissionError({ kind: 'context_rejected', message: copy })
            setPhase('form')
            return
          } else if (event === 'error') {
            const payload = data as { code: string; message: string }
            if (payload.code === 'rate_limited') {
              setSubmissionError({ kind: 'rate_limited', message: payload.message })
            } else if (GATE1_ERROR_CODES.has(payload.code)) {
              setSubmissionError({ kind: 'gate1', message: payload.message })
            } else {
              setSubmissionError({ kind: 'retryable', message: GENERIC_REVIEW_ERROR_MESSAGE })
            }
            setPhase('form')
            return
          } else if (event === 'review_failed') {
            const payload = data as { message: string }
            setSubmissionError({ kind: 'retryable', message: payload.message })
            setPhase('form')
            return
          } else if (event === 'report') {
            setReport(data as ReportPayload)
            setPhase('complete')
            return
          }
          // Unknown event names are ignored for forward-compat.
        }
      } catch {
        setSubmissionError({ kind: 'retryable', message: GENERIC_SERVER_ERROR_MESSAGE })
        setPhase('form')
      } finally {
        submittingRef.current = false
        onSettled?.()
      }
    },
    [onSettled],
  )

  const submit = useCallback(async () => {
    lastSubmittedRef.current = { text, attachments }
    return runReview(text, attachments)
  }, [runReview, text, attachments])

  const resubmit = useCallback(
    () => runReview(lastSubmittedRef.current.text, lastSubmittedRef.current.attachments),
    [runReview],
  )

  return {
    text,
    setText,
    attachments,
    addFiles,
    removeAttachment,
    fileRejections,
    dismissFileRejection,
    loadExample,
    phase,
    progress,
    submissionError,
    report,
    submit,
    resubmit,
    resetForm,
  }
}
