import { useState } from 'react'

import { useAuth } from '../auth/AuthProvider'
import { ReportView } from '../report/ReportView'
import { PRIVACY_CONSENT_STORAGE_KEY } from './constants'
import { LoadingState } from './LoadingState'
import { PrivacyDisclosureModal } from './PrivacyDisclosure'
import { SubmissionInterface } from './SubmissionInterface'
import { useRateLimit } from './useRateLimit'
import { useSubmission } from './useSubmission'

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

/**
 * Orchestrates the single-page submission flow: form -> loading -> report,
 * plus first-session privacy gating.
 */
export function SubmissionPage() {
  const { user } = useAuth()
  const [privacyAcknowledged, setPrivacyAcknowledged] = useState(() => readStoredConsent(user?.id))
  const rateLimit = useRateLimit()
  const submission = useSubmission({ onSettled: rateLimit.refetch })

  function acknowledgePrivacy() {
    setPrivacyAcknowledged(true)
    // v1: the server-side `user_profiles.consent_granted` column defaults TRUE at
    // profile creation (PRD 9's v1 design), so no explicit write-back is needed
    // here; this key only drives the client-side first-session modal gating.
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
      return (
        <div className="mx-auto max-w-2xl px-6 py-16 text-center">
          <h2 className="text-xl font-semibold text-slate-900">Review complete.</h2>
          <p className="mt-2 text-sm text-slate-500">
            The report couldn't be displayed. Please start a new review.
          </p>
          <button
            type="button"
            onClick={submission.resetForm}
            className="mt-6 rounded-md bg-slate-900 px-4 py-2 text-sm font-semibold text-white transition-opacity hover:opacity-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
          >
            Start a new review
          </button>
        </div>
      )
    }

    return (
      <ReportView
        report={submission.report}
        onResubmit={() => void submission.submit()}
        onStartNewReview={submission.resetForm}
      />
    )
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
      submissionError={submission.submissionError}
      onSubmit={() => void submission.submit()}
      onResetForm={submission.resetForm}
      privacyAcknowledged={privacyAcknowledged}
      rateLimit={rateLimit.status}
    />
  )
}
