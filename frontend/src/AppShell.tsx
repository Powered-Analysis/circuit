import { useLayoutEffect, useRef, useState } from 'react'

import { useAuth } from './auth/AuthProvider'
import { HistoryView } from './history/HistoryView'
import { ReportView } from './report/ReportView'
import { SettingsView } from './settings/SettingsView'
import { SubmissionPage } from './submission/SubmissionPage'
import { useRateLimit } from './submission/useRateLimit'
import { useSubmission } from './submission/useSubmission'

type ShellView = 'new' | 'current' | 'history' | 'settings'

interface NavButtonProps {
  active: boolean
  onClick: () => void
  children: string
}

function NavButton({ active, onClick, children }: NavButtonProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-current={active ? 'page' : undefined}
      className={`rounded-md px-3 py-1.5 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500 ${
        active ? 'bg-slate-900 text-white' : 'text-slate-600 hover:bg-slate-100'
      }`}
    >
      {children}
    </button>
  )
}

export function AppShell() {
  const { user, signOut } = useAuth()
  // Lifted here (rather than into SubmissionPage/HistoryView) so switching
  // views never unmounts SubmissionPage — see the `hidden` render below.
  const [view, setView] = useState<ShellView>('new')
  // Also lifted here (rather than inside SubmissionPage) so the nav bar can
  // tell a report apart from a blank draft — see `hasReport` below.
  const rateLimit = useRateLimit()
  const submission = useSubmission({ onSettled: rateLimit.refetch })
  const hasReport = submission.report !== null

  const shownReportIdRef = useRef<string | null>(null)
  // Layout effect (not useEffect) so the switch to the report happens before
  // paint — no intermediate empty/compose frame between the loading state and
  // the finished report.
  useLayoutEffect(() => {
    const requestId = submission.report?.request_id ?? null
    if (requestId !== null && requestId !== shownReportIdRef.current) {
      shownReportIdRef.current = requestId
      // Only pull the user to the report if they were watching the submission
      // flow — never yank them out of history/settings.
      setView((current) => (current === 'new' ? 'current' : current))
    }
  }, [submission.report])

  // resetForm only blanks the draft (issue #283: it no longer clears the
  // report), so this still guards against wiping mid-draft typing when the
  // user is already on a blank "New review" form.
  function goToNewReview() {
    if (submission.phase === 'complete') {
      submission.resetForm()
    }
    setView('new')
  }

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 border-b border-slate-200 bg-white px-4 py-4 sm:px-6">
        <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
          <h1>
            <button
              type="button"
              onClick={goToNewReview}
              aria-label="Circuit — start a new review"
              className="block rounded-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
            >
              <img src="/circuit-logo.svg" alt="" className="h-7 w-auto" />
            </button>
          </h1>
          <nav aria-label="Primary" className="flex flex-wrap items-center gap-1">
            <NavButton active={view === 'new'} onClick={goToNewReview}>
              New review
            </NavButton>
            {hasReport && (
              <NavButton active={view === 'current'} onClick={() => setView('current')}>
                Current review
              </NavButton>
            )}
            <NavButton active={view === 'history'} onClick={() => setView('history')}>
              Your reports
            </NavButton>
            <NavButton active={view === 'settings'} onClick={() => setView('settings')}>
              Settings
            </NavButton>
          </nav>
        </div>
        <div className="flex min-w-0 items-center gap-3 text-sm text-slate-600">
          <span className="hidden max-w-[40vw] truncate sm:block">Signed in as {user?.email}</span>
          <button
            type="button"
            onClick={() => void signOut()}
            className="rounded-md border border-slate-300 px-3 py-1.5 font-medium text-slate-700 transition-colors hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
          >
            Sign out
          </button>
        </div>
      </header>
      <main>
        {/* Compose flow (form + loading). Always mounted so an in-flight review survives a trip to another tab and back. */}
        <div hidden={view !== 'new'}>
          <SubmissionPage submission={submission} rateLimit={rateLimit} />
        </div>
        {/*
          Current review — kept mounted while a report is resident so its chat
          EventSource (and thus the server session) is not evicted until the
          review is replaced; keyed by request_id so a genuinely new report
          gets a fresh chat thread.
        */}
        {submission.report && (
          <div hidden={view !== 'current'}>
            <ReportView
              key={submission.report.request_id}
              report={submission.report}
              onResubmit={() => {
                setView('new')
                void submission.resubmit()
              }}
              onStartNewReview={goToNewReview}
            />
          </div>
        )}
        {view === 'history' && <HistoryView />}
        {view === 'settings' && <SettingsView />}
      </main>
    </div>
  )
}
