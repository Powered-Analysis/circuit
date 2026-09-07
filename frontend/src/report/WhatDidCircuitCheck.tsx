import { useState } from 'react'

import { CATEGORY_LABELS, WHAT_DID_CIRCUIT_CHECK_HEADING } from './constants'
import type { ReviewerCategory } from './types'

interface WhatDidCircuitCheckProps {
  categories: ReviewerCategory[]
}

function CheckIcon() {
  return (
    <svg viewBox="0 0 20 20" aria-hidden="true" className="h-3.5 w-3.5 shrink-0 text-emerald-600">
      <path d="M4 10.5l3.5 3.5L16 5.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

/**
 * Expandable section listing categories that passed clean (PRD 10 § Report
 * UI). Passing categories are surfaced by name only: the per-category "why it
 * passed" reasoning-summary explanation PRD 10/PRD 3 originally called for here
 * was scrapped in PR #103 review — see conformance issue #105 reconciling the
 * PRDs with that decision.
 */
export function WhatDidCircuitCheck({ categories }: WhatDidCircuitCheckProps) {
  const [expanded, setExpanded] = useState(false)

  return (
    <section className="mt-8 rounded-md border border-slate-200 bg-white px-4 py-3">
      <button
        type="button"
        onClick={() => setExpanded((current) => !current)}
        aria-expanded={expanded}
        className="flex w-full items-center justify-between text-left text-sm font-medium text-slate-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
      >
        <span>{WHAT_DID_CIRCUIT_CHECK_HEADING}</span>
        <span aria-hidden="true" className="text-slate-400">
          {expanded ? '−' : '+'}
        </span>
      </button>
      {expanded && (
        <ul className="mt-3 space-y-1.5 text-sm text-slate-600">
          {categories.map((category) => (
            <li key={category} className="flex items-center gap-2">
              <CheckIcon />
              {CATEGORY_LABELS[category]}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
