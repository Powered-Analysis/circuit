import { useRef } from 'react'

import { ChatPanel, type ChatPanelHandle } from '../chat/ChatPanel'
import { useChat } from '../chat/useChat'
import { SEVERITY_TIER_HEADINGS } from './constants'
import { FindingCard } from './FindingCard'
import { OutcomeStateNotice } from './OutcomeStateNotice'
import { ReportSummary } from './ReportSummary'
import { ReviewNotice } from './ReviewNotice'
import { bySeverityTier, cleanPassCategories, withCategoryIndex } from './utils'
import { WhatDidCircuitCheck } from './WhatDidCircuitCheck'
import type { ReportPayload } from './types'

interface ReportViewProps {
  report: ReportPayload
  /** Technical-failure notices' resubmit affordance — re-runs the same submission. */
  onResubmit: () => void
  onStartNewReview: () => void
}

export function ReportView({ report, onResubmit, onStartNewReview }: ReportViewProps) {
  const tiers = bySeverityTier(withCategoryIndex(report.report.findings))
  const cleanPasses = cleanPassCategories(report.report.findings_by_category)
  const hasOutcomeNotices = report.inconclusive_categories.length > 0 || report.unavailable_categories.length > 0

  const chat = useChat({ sessionId: report.session_id, requestId: report.request_id })
  const chatPanelRef = useRef<ChatPanelHandle>(null)

  function handleChatAboutFinding(prompt: string) {
    void chat.sendMessage(prompt, 'starter')
    chatPanelRef.current?.focus()
  }

  return (
    <div className="mx-auto max-w-5xl px-6 py-10">
      {/*
        Two-column report/chat split (~70/30) on large screens; the chat column is
        sticky so a question that occurs mid-read stays reachable without scrolling
        back down. This supersedes PRD 10's "chat below the report" layout per Nicky's
        canonical decision on PR #116 (a PRD change is flagged to the PM — see #119).
        Stacks to a single column (report, then chat) on narrow screens.
      */}
      <div className="lg:grid lg:grid-cols-[minmax(0,7fr)_minmax(0,3fr)] lg:gap-8">
        <div>
          <ReviewNotice notices={report.review_notices} />

          <ReportSummary
            verdict={report.verdict}
            findingCount={report.finding_count}
            findings={report.report.findings}
            disclaimer={report.disclaimer}
          />

          {(['critical', 'standard'] as const).map((severity) => {
            const entries = tiers[severity]
            if (entries.length === 0) return null
            return (
              <section key={severity} className="mt-8" aria-labelledby={`${severity}-findings-heading`}>
                <h2
                  id={`${severity}-findings-heading`}
                  className="text-xs font-semibold uppercase tracking-wide text-slate-500"
                >
                  {SEVERITY_TIER_HEADINGS[severity]}
                </h2>
                {/*
                  Two-column card grid from the md breakpoint (Nicky's original
                  report layout); cards are notification-sized so two fit side by
                  side in the ~70% report column. Single column on phones.
                */}
                <div className="mt-3 grid grid-cols-1 gap-4 md:grid-cols-2">
                  {entries.map(({ finding, categoryIndex }) => (
                    <FindingCard
                      key={`${finding.error_category}-${categoryIndex}`}
                      finding={finding}
                      requestId={report.request_id}
                      categoryIndex={categoryIndex}
                      onChatAboutFinding={handleChatAboutFinding}
                      chatDisabled={chat.status !== 'active'}
                    />
                  ))}
                </div>
              </section>
            )
          })}

          {cleanPasses.length > 0 && <WhatDidCircuitCheck categories={cleanPasses} />}

          {hasOutcomeNotices && (
            <section className="mt-8 space-y-3" aria-labelledby="category-outcomes-heading">
              <h2 id="category-outcomes-heading" className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Category outcomes
              </h2>
              {report.inconclusive_categories.map((category) => (
                <OutcomeStateNotice key={category} kind="inconclusive" category={category} />
              ))}
              {report.unavailable_categories.map((unavailable) => (
                <OutcomeStateNotice
                  key={unavailable.category}
                  kind="unavailable"
                  category={unavailable.category}
                  onResubmit={onResubmit}
                />
              ))}
            </section>
          )}
        </div>

        {/*
          `lg:self-start` keeps this cell at content height so `lg:sticky` tracks the
          full scroll of the taller report column; the max-height + overflow let a long
          conversation scroll within the pinned panel instead of running off-screen.
        */}
        <aside className="mt-8 lg:mt-0 lg:sticky lg:top-6 lg:self-start lg:max-h-[calc(100vh-3rem)] lg:overflow-y-auto">
          <ChatPanel ref={chatPanelRef} chat={chat} />
        </aside>
      </div>

      <div className="mt-10 flex justify-center">
        <button
          type="button"
          onClick={onStartNewReview}
          className="rounded-md bg-slate-900 px-4 py-2 text-sm font-semibold text-white transition-opacity hover:opacity-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
        >
          Start a new review
        </button>
      </div>
    </div>
  )
}
