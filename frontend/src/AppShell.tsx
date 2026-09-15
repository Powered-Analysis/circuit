import { useState } from 'react'

import { useAuth } from './auth/AuthProvider'
import { HistoryView } from './history/HistoryView'
import { SettingsView } from './settings/SettingsView'
import { SubmissionPage } from './submission/SubmissionPage'
import { useRateLimit } from './submission/useRateLimit'
import { useSubmission } from './submission/useSubmission'

type ShellView = 'submit' | 'history' | 'settings'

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
  const [view, setView] = useState<ShellView>('submit')
  // Also lifted here (rather than inside SubmissionPage) so the nav bar can
  // tell a report apart from a blank draft — see `showingReport` below.
  const rateLimit = useRateLimit()
  const submission = useSubmission({ onSettled: rateLimit.refetch })
  const showingReport = submission.phase === 'complete'

  // Only clears the draft when there's a report to navigate away from —
  // clicking this while mid-draft (already the "submit" view) must not wipe
  // unsaved text.
  function goToNewReview() {
    if (showingReport) {
      submission.resetForm()
    }
    setView('submit')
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
            <NavButton active={view === 'submit' && !showingReport} onClick={goToNewReview}>
              New review
            </NavButton>
            {showingReport && (
              <NavButton active={view === 'submit'} onClick={() => setView('submit')}>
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
        {/*
          Always mounted so an in-flight review/report survives a trip to the
          history view and back (PRD 10 "no idle timeout" / session persistence
          spirit) — only `HistoryView` remounts per visit, refetching each time.
        */}
        <div hidden={view !== 'submit'}>
          <SubmissionPage submission={submission} rateLimit={rateLimit} />
        </div>
        {view === 'history' && <HistoryView />}
        {view === 'settings' && <SettingsView />}
      </main>
    </div>
  )
}
