import { useEffect, useRef, useState } from 'react'

// Canonical copy per PRD 9 § Consent & Disclosure Model (ratified by Nicky,
// 2026-09-07). This is the governing statement of Circuit's data policies —
// reproduce it verbatim; do not paraphrase or summarize. PRD 10 owns
// placement/rendering only.
export const ONE_SENTENCE_ORIENTATION =
  'Circuit is a skeptical second reviewer for AI-generated analysis — paste in a finished analysis and Circuit will critique it for common errors before you act on it.'

const COMPACT_DISCLOSURE_TEXT =
  "Circuit stores your analysis, the feedback it generates, and your chat for 90 days, then deletes them; your report stays until you delete it or your account. Circuit also sends your submission to Anthropic, which retains it for up to 30 days. Avoid submitting information you're not permitted to share with third-party service providers."

const LINK_CLASSNAME = 'underline underline-offset-2 hover:text-slate-900'

function ExternalLink({ href }: { href: string }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className={LINK_CLASSNAME}>
      {href}
    </a>
  )
}

export function FullDisclosureBody() {
  return (
    <div className="space-y-4">
      <p className="font-semibold text-slate-900">
        Read this carefully before submitting private and/or sensitive data.
      </p>

      <div>
        <p className="font-semibold text-slate-900">How Circuit Uses Your Data</p>
        <p className="mt-1">
          When you submit a data analysis, both Circuit and a third-party AI provider (Anthropic)
          process your data. Circuit and Anthropic have independent policies for data retention
          and data use. By submitting your data to Circuit, you are agreeing to both parties' data
          retention and use policies. Avoid submitting information you are not permitted to share
          with third-party service providers.
        </p>
      </div>

      <div>
        <p className="font-semibold text-slate-900">Circuit Policies — Data Retention</p>
        <p className="mt-1">
          Circuit stores your data, the written feedback Circuit generates about it (including any
          passages of your analysis that the feedback quotes), and any follow-up chat messages for
          up to 90 days, after which this data is permanently deleted.
        </p>
        <p className="mt-2">
          Your completed Circuit evaluation report is kept for as long as you keep your account,
          so you can return to it later using its saved link. If you choose to generate a public
          link for a report, anyone who has that link can view that report — including any
          passages of your analysis it quotes. Reports are private unless you do this. Your
          reports, and any public links to them, are deleted when you delete your data or your
          account.
        </p>
        <p className="mt-2">
          Circuit also retains, indefinitely, a limited set of non-identifying summary information
          about each review, such as the overall verdict, the number and severity of findings, and
          technical usage metrics (timing, volume). This information cannot be traced back to you
          or to the content of your analysis, and we use it to improve the quality of Circuit's
          reviews over time.
        </p>
        <p className="mt-2">
          You can delete all of your data at any time from your account settings, and deleting
          your account deletes your data as well. Either action permanently removes your
          submissions, the feedback generated about them, your reports, and your chat history,
          ahead of the retention periods above. We keep only a minimal record of your email
          address to note that the account was closed.
        </p>
      </div>

      <div>
        <p className="font-semibold text-slate-900">
          Circuit Policies — Data Storage and Security
        </p>
        <p className="mt-1">
          Circuit stores your data using Supabase, a managed cloud database and storage provider,
          and runs its application on Fly.io, a cloud hosting provider. Both process your data on
          Circuit's behalf and under the retention and deletion terms described above, and both
          maintain SOC 2 Type 2 certification. Data is encrypted in transit and at rest. You can
          review each provider's security practices at{' '}
          <ExternalLink href="https://supabase.com/docs/guides/security" /> and{' '}
          <ExternalLink href="https://fly.io/docs/security/security-at-fly-io/" />.
        </p>
      </div>

      <div>
        <p className="font-semibold text-slate-900">Circuit Policies — Data Use</p>
        <p className="mt-1">
          Circuit uses your data only to produce your review, to improve the quality of Circuit's
          reviews, and to evaluate how well our system performs. Only the Circuit team can access
          it, with one exception you control: if you generate a public link for a report, anyone
          who has that link can view that report. Apart from a report you choose to share this
          way, your data is never shared with other users or any outside party, and it is never
          used to train AI models.
        </p>
      </div>

      <div>
        <p className="font-semibold text-slate-900">
          Anthropic Policies (as of 6 September 2026) — Data Retention
        </p>
        <p className="mt-1">
          Submitted data and Claude's responses are retained by Anthropic for up to 30 days, then
          deleted. When your analysis triggers Claude to run code in a sandboxed container, the
          container's data, including any files or intermediate outputs generated during
          execution, is retained for up to 30 days. (If a submission is flagged by Anthropic's
          automated safety systems, Anthropic may retain the associated inputs and outputs for up
          to 2 years, regardless of the retention periods above.)
        </p>
      </div>

      <div>
        <p className="font-semibold text-slate-900">Anthropic Policies — Data Use</p>
        <p className="mt-1">
          Your data is not used to train Anthropic's AI models. Circuit has not opted into
          Anthropic's Development Partner Program or any other data-sharing arrangement for model
          improvement.
        </p>
      </div>

      <p>
        For more information on Anthropic's Data Retention and Data Use policies, please see{' '}
        <ExternalLink href="https://platform.claude.com/docs/en/manage-claude/api-and-data-retention" />
        .
      </p>
    </div>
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
          <FullDisclosureBody />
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
          {expanded ? 'Hide full data policy' : 'Full data policy →'}
        </button>
      </p>
      {expanded && (
        <div className="mt-2 max-h-72 overflow-y-auto border-t border-slate-200 pt-2 text-slate-600">
          <FullDisclosureBody />
        </div>
      )}
    </div>
  )
}
