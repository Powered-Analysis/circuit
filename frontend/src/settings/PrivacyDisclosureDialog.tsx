import { useEffect, useRef } from 'react'

import { FullDisclosureList, ONE_SENTENCE_ORIENTATION } from '../submission/PrivacyDisclosure'

const FOCUSABLE_SELECTOR =
  'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])'

interface PrivacyDisclosureDialogProps {
  onClose: () => void
}

/**
 * Settings-triggered re-read of the privacy disclosure. Unlike
 * PrivacyDisclosureModal (the first-session must-acknowledge gate that writes
 * consent), this is a pure review: Escape, the backdrop, and a close button
 * all dismiss it, and dismissing never touches consent state.
 */
export function PrivacyDisclosureDialog({ onClose }: PrivacyDisclosureDialogProps) {
  const dialogRef = useRef<HTMLDivElement>(null)
  const closeButtonRef = useRef<HTMLButtonElement>(null)
  const previouslyFocused = useRef<HTMLElement | null>(null)

  useEffect(() => {
    previouslyFocused.current = document.activeElement as HTMLElement | null
    closeButtonRef.current?.focus()
    return () => {
      previouslyFocused.current?.focus?.()
    }
  }, [])

  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        event.preventDefault()
        onClose()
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
  }, [onClose])

  return (
    <div
      className="fixed inset-0 z-50 flex min-h-screen items-center justify-center bg-slate-900/50 px-4 py-8"
      onClick={onClose}
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="privacy-disclosure-dialog-title"
        onClick={(event) => event.stopPropagation()}
        className="w-full max-w-lg rounded-xl border border-slate-200 bg-white p-6 shadow-lg"
      >
        <div className="flex items-start justify-between gap-4">
          <h2 id="privacy-disclosure-dialog-title" className="text-lg font-semibold text-slate-900">
            Privacy disclosure
          </h2>
          <button
            ref={closeButtonRef}
            type="button"
            onClick={onClose}
            aria-label="Close privacy disclosure"
            className="rounded-md p-1 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
          >
            ✕
          </button>
        </div>
        <p className="mt-2 text-sm text-slate-600">{ONE_SENTENCE_ORIENTATION}</p>
        <div className="mt-4 max-h-72 overflow-y-auto rounded-md border border-slate-100 bg-slate-50 p-4 text-sm text-slate-700">
          <FullDisclosureList />
        </div>
        <button
          type="button"
          onClick={onClose}
          className="mt-5 w-full rounded-md border border-slate-300 px-3 py-2 text-sm font-semibold text-slate-700 transition-colors hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
        >
          Close
        </button>
      </div>
    </div>
  )
}
