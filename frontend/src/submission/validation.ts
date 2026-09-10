import {
  ACCEPTED_FIGURE_MIME_TYPES,
  ACCEPTED_REPORT_MIME_TYPES,
  EXTENSION_MIME_FALLBACK,
  MAX_ATTACHMENTS,
  MAX_FIGURE_SIZE_BYTES,
  MAX_FILE_SIZE_BYTES,
  MAX_PASTED_TEXT_CHARS,
  TRANSCODABLE_FIGURE_MIME_TYPES,
} from './constants'
import type { AttachmentType } from './types'

function extensionOf(filename: string): string {
  const index = filename.lastIndexOf('.')
  return index === -1 ? '' : filename.slice(index).toLowerCase()
}

export function classifyFile(file: File): { attachmentType: AttachmentType; mimeType: string } | null {
  const reportedMime = file.type
  if (ACCEPTED_FIGURE_MIME_TYPES.has(reportedMime)) {
    return { attachmentType: 'figure', mimeType: reportedMime }
  }
  if (ACCEPTED_REPORT_MIME_TYPES.has(reportedMime)) {
    return { attachmentType: 'report', mimeType: reportedMime }
  }
  return EXTENSION_MIME_FALLBACK[extensionOf(file.name)] ?? null
}

export type FileValidation =
  | { ok: true; attachmentType: AttachmentType; mimeType: string }
  | { ok: false; reason: string }

export function validateNewFile(file: File, currentAttachmentCount: number): FileValidation {
  if (currentAttachmentCount >= MAX_ATTACHMENTS) {
    return {
      ok: false,
      reason: `"${file.name}" wasn't added — you can attach up to ${MAX_ATTACHMENTS} files per submission.`,
    }
  }
  if (file.size > MAX_FILE_SIZE_BYTES) {
    return { ok: false, reason: `"${file.name}" is larger than the 10 MB per-file limit.` }
  }
  const classified = classifyFile(file)
  if (!classified) {
    return { ok: false, reason: `"${file.name}" isn't a supported file type.` }
  }
  if (
    classified.attachmentType === 'figure' &&
    !TRANSCODABLE_FIGURE_MIME_TYPES.has(classified.mimeType) &&
    file.size > MAX_FIGURE_SIZE_BYTES
  ) {
    return {
      ok: false,
      reason: `"${file.name}" is too large — figures must be under 3.75 MB. Try exporting it at a lower resolution.`,
    }
  }
  return { ok: true, ...classified }
}

export function isOverCharLimit(text: string): boolean {
  return text.length > MAX_PASTED_TEXT_CHARS
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  const units = ['KB', 'MB', 'GB']
  let value = bytes / 1024
  let unitIndex = 0
  while (value >= 1024 && unitIndex < units.length - 1) {
    value /= 1024
    unitIndex += 1
  }
  const rounded = value >= 10 ? Math.round(value) : Math.round(value * 10) / 10
  return `${rounded} ${units[unitIndex]}`
}

/**
 * Time remaining until the daily reset, as a countdown string (PRD 8 renders
 * the reset as a UTC countdown, not an absolute local timestamp). `short` →
 * "in 4h 12m"; `long` → "in 4 hours 12 minutes".
 */
export function formatResetCountdown(resetsAt: string, style: 'short' | 'long'): string {
  const ms = new Date(resetsAt).getTime() - Date.now()
  if (Number.isNaN(ms)) return ''
  const totalMinutes = Math.max(0, Math.floor(ms / 60_000))
  const hours = Math.floor(totalMinutes / 60)
  const minutes = totalMinutes % 60
  if (style === 'short') {
    return hours > 0 ? `in ${hours}h ${minutes}m` : `in ${minutes}m`
  }
  const parts: string[] = []
  if (hours > 0) parts.push(`${hours} ${hours === 1 ? 'hour' : 'hours'}`)
  parts.push(`${minutes} ${minutes === 1 ? 'minute' : 'minutes'}`)
  return `in ${parts.join(' ')}`
}

/** Always-visible remaining-count line (PRD 8: "X of 10 left; resets at midnight UTC (in 4h 12m)."). */
export function formatRemainingCount(remaining: number, limit: number, resetsAt: string): string {
  return `${remaining} of ${limit} left; resets at midnight UTC (${formatResetCountdown(resetsAt, 'short')})`
}

/** At-limit inline error, canonical copy from PRD 8. */
export function formatRateLimitReached(limit: number, resetsAt: string): string {
  return `You've reached your daily limit of ${limit} critiques. Your limit resets at midnight UTC (${formatResetCountdown(resetsAt, 'long')}). For a higher limit, contact the operator.`
}

export interface SubmitGateInput {
  text: string
  attachmentCount: number
  privacyAcknowledged: boolean
}

/**
 * Returns a short user-facing explanation for why submit is disabled, or null
 * when the form content itself is submittable. The rate-limit gate is handled
 * separately by the caller so it can render PRD 8's dedicated at-limit copy.
 */
export function getSubmitBlockedReason(input: SubmitGateInput): string | null {
  if (isOverCharLimit(input.text)) {
    return `Your pasted text is over the ${MAX_PASTED_TEXT_CHARS.toLocaleString()}-character limit. Trim it before submitting.`
  }
  if (!input.text.trim() && input.attachmentCount === 0) {
    return 'Paste analysis text or attach at least one file before submitting.'
  }
  if (!input.privacyAcknowledged) {
    return 'Acknowledge the privacy notice above to continue.'
  }
  return null
}
