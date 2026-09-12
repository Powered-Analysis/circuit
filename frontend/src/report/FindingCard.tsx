import { buildFindingChatPrompt } from '../chat/constants'
import { CATEGORY_LABELS, SEVERITY_LABELS } from './constants'
import { useFindingVote } from './useFindingVote'
import type { Finding } from './types'

interface FindingCardProps {
  finding: Finding
  requestId: string
  /** Position within this finding's own category list — the `/api/feedback` `finding_index` (see `utils.ts::withCategoryIndex`). */
  categoryIndex: number
  onChatAboutFinding: (prompt: string) => void
  chatDisabled: boolean
}

function CriticalIcon() {
  return (
    <svg viewBox="0 0 20 20" aria-hidden="true" className="h-3.5 w-3.5 shrink-0">
      <path
        d="M10 2.6l8.4 14.6a1 1 0 01-.87 1.5H2.47a1 1 0 01-.87-1.5L10 2.6z"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinejoin="round"
      />
      <path d="M10 8v3.8M10 14.3h.01" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  )
}

function StandardIcon() {
  return (
    <svg viewBox="0 0 20 20" aria-hidden="true" className="h-3.5 w-3.5 shrink-0">
      <circle cx="10" cy="10" r="7.3" fill="none" stroke="currentColor" strokeWidth="1.4" />
      <path d="M10 8.8v4M10 6.4h.01" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  )
}

function ThumbUpIcon() {
  return (
    <svg viewBox="0 0 20 20" aria-hidden="true" className="h-3.5 w-3.5">
      <path
        d="M7 8.5V17h7.7a1.5 1.5 0 001.45-1.14l1.2-5A1.5 1.5 0 0015.9 9H12l.6-3.3a1.4 1.4 0 00-2.5-1.1L7 8.5z"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.3"
        strokeLinejoin="round"
      />
      <path d="M4 8.5h3V17H4z" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round" />
    </svg>
  )
}

function ThumbDownIcon() {
  return (
    <svg viewBox="0 0 20 20" aria-hidden="true" className="h-3.5 w-3.5 rotate-180">
      <path
        d="M7 8.5V17h7.7a1.5 1.5 0 001.45-1.14l1.2-5A1.5 1.5 0 0015.9 9H12l.6-3.3a1.4 1.4 0 00-2.5-1.1L7 8.5z"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.3"
        strokeLinejoin="round"
      />
      <path d="M4 8.5h3V17H4z" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round" />
    </svg>
  )
}

interface VoteButtonProps {
  direction: 'up' | 'down'
  active: boolean
  disabled: boolean
  onClick: () => void
}

function VoteButton({ direction, active, disabled, onClick }: VoteButtonProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-pressed={active}
      aria-label={
        direction === 'up'
          ? 'Mark this finding as helpful for improving your analysis'
          : 'Mark this finding as not helpful for improving your analysis'
      }
      className={`flex h-7 w-7 items-center justify-center rounded-md border transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500 disabled:cursor-not-allowed disabled:opacity-50 ${
        active
          ? 'border-slate-900 bg-slate-900 text-white'
          : 'border-slate-200 text-slate-500 hover:bg-slate-100 hover:text-slate-600'
      }`}
    >
      {direction === 'up' ? <ThumbUpIcon /> : <ThumbDownIcon />}
    </button>
  )
}

export function FindingCard({
  finding,
  requestId,
  categoryIndex,
  onChatAboutFinding,
  chatDisabled,
}: FindingCardProps) {
  const { vote, pending, error, castVote } = useFindingVote({
    requestId,
    category: finding.error_category,
    findingIndex: categoryIndex,
  })

  const isCritical = finding.severity === 'critical'
  const categoryLabel = CATEGORY_LABELS[finding.error_category]

  function handleChatAboutFinding() {
    const prompt = buildFindingChatPrompt({
      category: categoryLabel,
      severity: SEVERITY_LABELS[finding.severity],
      title: finding.title || finding.explanation,
    })
    onChatAboutFinding(prompt)
  }

  return (
    <article
      className={`rounded-lg border border-slate-200 bg-white p-4 ${
        isCritical ? 'border-l-4 border-l-red-600' : 'border-l-4 border-l-amber-500'
      }`}
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className="inline-flex items-center rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs font-medium text-slate-600">
          {categoryLabel}
        </span>
        <span
          className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-semibold ${
            isCritical ? 'bg-red-50 text-red-700' : 'bg-amber-50 text-amber-800'
          }`}
        >
          {isCritical ? <CriticalIcon /> : <StandardIcon />}
          {SEVERITY_LABELS[finding.severity]}
        </span>
        {finding.not_fixable && (
          <span className="inline-flex items-center rounded-full border border-slate-300 bg-white px-2 py-0.5 text-xs font-medium text-slate-600">
            Not fixable through revision
          </span>
        )}
      </div>

      {finding.title && (
        <h3 className="mt-3 text-sm font-semibold text-slate-900">{finding.title}</h3>
      )}

      <p className="mt-3 text-sm text-slate-700">
        <span className="font-medium text-slate-500">Remediation outlook: </span>
        {finding.remediation_outlook}
      </p>

      <blockquote className="mt-3 border-l-2 border-slate-200 pl-3 text-sm italic text-slate-600">
        {finding.evidence}
      </blockquote>

      <p className="mt-3 text-sm text-slate-700">{finding.explanation}</p>

      <p className="mt-3 text-sm text-slate-700">
        <span className="font-medium text-slate-500">Next step: </span>
        {finding.next_step}
      </p>

      <div className="mt-3">
        <button
          type="button"
          onClick={handleChatAboutFinding}
          disabled={chatDisabled}
          aria-label={`Chat about this ${categoryLabel} finding`}
          className="rounded-md border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500 disabled:cursor-not-allowed disabled:opacity-50"
        >
          Chat about this finding
        </button>
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3">
        <span className="text-xs text-slate-500">Was this finding helpful for improving your analysis?</span>
        <VoteButton direction="up" active={vote === 'up'} disabled={pending} onClick={() => void castVote('up')} />
        <VoteButton direction="down" active={vote === 'down'} disabled={pending} onClick={() => void castVote('down')} />
        {error && (
          <span role="alert" className="text-xs text-red-600">
            {error}
          </span>
        )}
      </div>
    </article>
  )
}
