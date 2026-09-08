import { useEffect, useRef, useState } from 'react'

// First-draft copy pending Powered Analysis voice review (PRD 10 lists
// disclosure copy as an outstanding question). Content coverage — what's
// logged, why, who has access, what's not done, the Anthropic API transit,
// retention, and full data-deletion — is fixed by PRD 9's Consent &
// Disclosure Model; only the wording is a draft.
export const ONE_SENTENCE_ORIENTATION =
  'Circuit is a skeptical second reviewer for AI-generated analysis — paste in a finished analysis and Circuit will critique it for common errors before you act on it.'

export const FULL_DISCLOSURE_POINTS = [
  "We log what you submit — pasted text, uploaded files, the reviewer findings Circuit produces, and any follow-up chat — so we can run and support your review.",
  'Only the Circuit team can see this data. It is never shared with other users or outside organizations, and never used to train AI models.',
  "Your submission is sent to Anthropic's API to power the review.",
  "We keep this data for up to 12 months, then anonymize or delete it.",
  'You can request full deletion of your data at any time from account settings (that control is arriving in a later update — for now, contact the Circuit team).',
]

const COMPACT_DISCLOSURE_TEXT =
  "Your text, files, and chat are logged to run this review. Only the Circuit team can see it — never shared externally or used to train AI. Submissions are sent to Anthropic's API and kept for 12 months."

export function FullDisclosureList() {
  return (
    <ul className="list-disc space-y-2 pl-5">
      {FULL_DISCLOSURE_POINTS.map((point) => (
        <li key={point}>{point}</li>
      ))}
    </ul>
  )
}

const FOCUSABLE_SELECTOR =
  'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])'

interface PrivacyDisclosureModalProps {
  onAcknowledge: () => void
}

/**
 * First-session blocking modal (PRD 10 / PRD 9). Must-acknowledge: dismissible
 * only via the acknowledge button, never Escape or a backdrop click.
 */
export function PrivacyDisclosureModal({ onAcknowledge }: PrivacyDisclosureModalProps) {
  const dialogRef = useRef<HTMLDivElement>(null)
  const acknowledgeButtonRef = useRef<HTMLButtonElement>(null)
  const previouslyFocused = useRef<HTMLElement | null>(null)

  useEffect(() => {
    previouslyFocused.current = document.activeElement as HTMLElement | null
    acknowledgeButtonRef.current?.focus()
    return () => {
      previouslyFocused.current?.focus?.()
    }
  }, [])

  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        event.preventDefault()
        event.stopPropagation()
        return
      }
      if (event.key !== 'Tab') return
      const container = dialogRef.current
      if (!container) return
      const focusable = Array.from(container.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR))
      if (focusable.length === 0) return
      const first = focusable[0]
      const last = focusable[focusable.length - 1]
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first.focus()
      }
    }
    document.addEventListener('keydown', handleKeyDown, true)
    return () => document.removeEventListener('keydown', handleKeyDown, true)
  }, [])

  return (
    <div className="fixed inset-0 z-50 flex min-h-screen items-center justify-center bg-slate-900/50 px-4 py-8">
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="privacy-disclosure-title"
        className="w-full max-w-lg rounded-xl border border-slate-200 bg-white p-6 shadow-lg"
      >
        <h2 id="privacy-disclosure-title" className="text-lg font-semibold text-slate-900">
          Before you submit
        </h2>
        <p className="mt-2 text-sm text-slate-600">{ONE_SENTENCE_ORIENTATION}</p>
        <div className="mt-4 max-h-72 overflow-y-auto rounded-md border border-slate-100 bg-slate-50 p-4 text-sm text-slate-700">
          <FullDisclosureList />
        </div>
        <button
          ref={acknowledgeButtonRef}
          type="button"
          onClick={onAcknowledge}
          className="mt-5 w-full rounded-md bg-slate-900 px-3 py-2 text-sm font-semibold text-white transition-opacity hover:opacity-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
        >
          I understand, continue
        </button>
      </div>
    </div>
  )
}

/** Compact persistent notice shown above submit once the first-session modal has been acknowledged. */
export function PrivacyNotice() {
  const [expanded, setExpanded] = useState(false)

  return (
    <div className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600">
      <p>
        {COMPACT_DISCLOSURE_TEXT}{' '}
        <button
          type="button"
          onClick={() => setExpanded((current) => !current)}
          aria-expanded={expanded}
          className="font-medium text-slate-700 underline underline-offset-2 hover:text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
        >
          {expanded ? 'Hide full details' : 'Full details'}
        </button>
      </p>
      {expanded && (
        <div className="mt-2 border-t border-slate-200 pt-2 text-slate-600">
          <FullDisclosureList />
        </div>
      )}
    </div>
  )
}
