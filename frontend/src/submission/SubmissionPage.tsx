import { useState } from 'react'

import { useAuth } from '../auth/AuthProvider'
import { apiUrl, getAuthHeaders } from '../lib/api'
import { RESUBMIT_LABEL } from '../report/constants'
import { PRIVACY_CONSENT_STORAGE_KEY } from './constants'
import { LoadingState } from './LoadingState'
import { PrivacyDisclosureModal } from './PrivacyDisclosure'
import { SubmissionInterface } from './SubmissionInterface'
import type { UseRateLimitResult } from './useRateLimit'
import type { UseSubmissionResult } from './useSubmission'

// Namespaced by user id so "one disclosure per user" (PRD 9) holds on a shared
// browser — one account acknowledging must not suppress the modal for the next.
function consentStorageKey(userId: string | undefined): string {
  return `${PRIVACY_CONSENT_STORAGE_KEY}:${userId ?? 'anon'}`
}

function readStoredConsent(userId: string | undefined): boolean {
  try {
    return window.localStorage.getItem(consentStorageKey(userId)) === 'true'
  } catch {
    return false
  }
}

// Best-effort: this is the audit trail, not the gate. A failed request here
// must not block the user from proceeding — they already saw and acknowledged
// the disclosure in this session — and the write is idempotent (PRD 10 §134),
// so the next acknowledgement (e.g. a later first session) simply retries it.
async function recordConsentServerSide(): Promise<void> {
  try {
    const headers = await getAuthHeaders()
    await fetch(apiUrl('/api/account/consent'), { method: 'POST', headers })
  } catch {
    // Network failure — nothing actionable for the user; see comment above.
  }
}

interface SubmissionPageProps {
  /** Lifted into AppShell so the nav bar can tell whether a report is showing — see AppShell's `hasReport`. */
  submission: UseSubmissionResult
  rateLimit: UseRateLimitResult
}

/**
 * Orchestrates the compose flow: form -> loading, plus first-session privacy
 * gating. The report itself is rendered by AppShell (see `hasReport`) so it
 * stays mounted while the user visits other tabs.
 */
export function SubmissionPage({ submission, rateLimit }: SubmissionPageProps) {
  const { user } = useAuth()
  const [privacyAcknowledged, setPrivacyAcknowledged] = useState(() => readStoredConsent(user?.id))

  function acknowledgePrivacy() {
    setPrivacyAcknowledged(true)
    void recordConsentServerSide()
    try {
      window.localStorage.setItem(consentStorageKey(user?.id), 'true')
    } catch {
      // localStorage unavailable (e.g. private browsing) — acknowledgement
      // still holds for this session via component state.
    }
  }

  if (!privacyAcknowledged) {
    return <PrivacyDisclosureModal onAcknowledge={acknowledgePrivacy} />
  }

  if (submission.phase === 'loading') {
    return <LoadingState progress={submission.progress} />
  }

  if (submission.phase === 'complete') {
    if (!submission.report) {
      // Defensive fallback for a `complete` phase with no report payload. Like a
      // per-category technical failure (ReportView `onResubmit`), this isn't the
      // user's fault, so retain-and-retry: `resubmit()` re-runs the exact submission
      // that produced this state, independent of the live draft.
      return (
        <div className="mx-auto max-w-2xl px-6 py-16 text-center">
          <h2 className="text-xl font-semibold text-slate-900">Review complete.</h2>
          <p className="mt-2 text-sm text-slate-500">
            The report couldn't be displayed. Your submission is saved — resubmit to try again.
          </p>
          <button
            type="button"
            onClick={() => void submission.resubmit()}
            className="mt-6 rounded-md bg-slate-900 px-4 py-2 text-sm font-semibold text-white transition-opacity hover:opacity-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
          >
            {RESUBMIT_LABEL}
          </button>
        </div>
      )
    }
    // The completed report is rendered by AppShell (kept mounted across tabs);
    // render nothing here so the compose form never flashes over the finished
    // report in the frame before AppShell switches to the "Current review" tab.
    return null
  }

  return (
    <SubmissionInterface
      text={submission.text}
      onTextChange={submission.setText}
      attachments={submission.attachments}
      onAddFiles={submission.addFiles}
      onRemoveAttachment={submission.removeAttachment}
      fileRejections={submission.fileRejections}
      onDismissFileRejection={submission.dismissFileRejection}
      onLoadExample={submission.loadExample}
      submissionError={submission.submissionError}
      onSubmit={() => void submission.submit()}
      onResetForm={submission.resetForm}
      privacyAcknowledged={privacyAcknowledged}
      rateLimit={rateLimit.status}
    />
  )
}
