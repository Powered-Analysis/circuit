import type { AttachmentType } from './types'

// Mirrors backend/app/models/input.py — the server is authoritative; this is
// a client-side mirror so users get feedback before a round trip.
export const MAX_PASTED_TEXT_CHARS = 50_000
export const MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024
// Figures: lower ceiling so base64 stays within the reviewer API's ~5 MB image limit (PRD 2).
export const MAX_FIGURE_SIZE_BYTES = 3_750_000
export const MAX_ATTACHMENTS = 5

export const ACCEPTED_REPORT_MIME_TYPES = new Set([
  'application/pdf',
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  'text/markdown',
  'text/plain',
  'text/rtf',
])

// Rasterized to PNG server-side before reaching any reviewer (issue #77 /
// Nicky's #35 ruling). A rasterized PNG's size doesn't track the source
// file's raw size (a tiny SVG can rasterize far larger), so validateNewFile
// skips the pre-transcode MAX_FIGURE_SIZE_BYTES check for these — same
// reasoning as the backend's classify_attachment.
export const TRANSCODABLE_FIGURE_MIME_TYPES = new Set([
  'image/heic',
  'image/heif',
  'image/svg+xml',
  'image/tiff',
  'image/bmp',
])

export const ACCEPTED_FIGURE_MIME_TYPES = new Set([
  'image/jpeg',
  'image/png',
  'image/gif',
  'image/webp',
  ...TRANSCODABLE_FIGURE_MIME_TYPES,
])

/**
 * Browsers sometimes report an empty `File.type` for less common extensions
 * (.md, .rtf, etc). This maps a lowercased extension to the MIME type the
 * server expects, so those files aren't rejected client-side on a technicality.
 * The server's Gate 1 is authoritative regardless.
 */
export const EXTENSION_MIME_FALLBACK: Record<string, { attachmentType: AttachmentType; mimeType: string }> = {
  '.pdf': { attachmentType: 'report', mimeType: 'application/pdf' },
  '.docx': {
    attachmentType: 'report',
    mimeType: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  },
  '.md': { attachmentType: 'report', mimeType: 'text/markdown' },
  '.markdown': { attachmentType: 'report', mimeType: 'text/markdown' },
  '.txt': { attachmentType: 'report', mimeType: 'text/plain' },
  '.rtf': { attachmentType: 'report', mimeType: 'text/rtf' },
  '.jpg': { attachmentType: 'figure', mimeType: 'image/jpeg' },
  '.jpeg': { attachmentType: 'figure', mimeType: 'image/jpeg' },
  '.png': { attachmentType: 'figure', mimeType: 'image/png' },
  '.gif': { attachmentType: 'figure', mimeType: 'image/gif' },
  '.webp': { attachmentType: 'figure', mimeType: 'image/webp' },
  '.heic': { attachmentType: 'figure', mimeType: 'image/heic' },
  '.heif': { attachmentType: 'figure', mimeType: 'image/heif' },
  '.svg': { attachmentType: 'figure', mimeType: 'image/svg+xml' },
  '.tif': { attachmentType: 'figure', mimeType: 'image/tiff' },
  '.tiff': { attachmentType: 'figure', mimeType: 'image/tiff' },
  '.bmp': { attachmentType: 'figure', mimeType: 'image/bmp' },
}

/**
 * Canonical PRD 4a Step 2b rejection copy, keyed by `rejection_type`. The
 * backend emits only the type, never the user-facing string — ported
 * verbatim from `frontend/test_harness.html`. PRD 10 renders, never rewords.
 */
export const REJECTION_COPY: Record<string, string> = {
  raw_data:
    "This looks like raw data rather than an analysis. Paste the AI's written interpretation or conclusions — not the underlying numbers — and we'll review it.",
  conversational_prompt:
    "This looks like a question or request, not a finished analysis. Run it in your AI tool first, then paste the results here and we'll review them.",
  non_analytical:
    "This doesn't appear to contain an analytical interpretation. Circuit reviews conclusions drawn from data — paste your analysis results and we'll take a look.",
  incoherent:
    "We couldn't quite make sense of this submission. Double-check that your full analysis pasted correctly, then resubmit.",
  not_english:
    'Circuit currently reviews analyses in English only. Paste an English-language version and we\'ll review it.',
  other:
    "This doesn't look like an analysis Circuit can review yet. Paste the AI's written conclusions or interpretation of your data and we'll take a look.",
}

/** Gate 1 server rejection codes (`app/dispatcher/dispatcher.py::_gate1_validate`) — rendered verbatim from the backend `message`. */
export const GATE1_ERROR_CODES = new Set([
  'text_too_long',
  'empty_submission',
  'too_many_attachments',
  'file_too_large',
  'figure_too_large',
  'unsupported_file_type',
  'invalid_attachments',
])

export const GENERIC_REVIEW_ERROR_MESSAGE =
  "Circuit couldn't complete the review of your submission. Please try again."

export const GENERIC_SERVER_ERROR_MESSAGE =
  'Something went wrong on our end. Your text has been kept — please try again in a moment.'

export const PROGRESS_TOTAL_STEPS = 8

export const PRIVACY_CONSENT_STORAGE_KEY = 'circuit.consent.acknowledged'
