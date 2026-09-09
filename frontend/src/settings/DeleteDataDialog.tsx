import { useFocusTrap } from '../lib/useFocusTrap'

interface DeleteDataDialogProps {
  onConfirm: () => void
  onCancel: () => void
  deleting: boolean
  error: string | null
}

/**
 * Confirmation dialog for the irreversible "delete my data" action (PRD 10
 * §129 requires confirmation before triggering full account/data deletion,
 * PRD 9 §292 / Q9-1/Q9-2).
 */
export function DeleteDataDialog({ onConfirm, onCancel, deleting, error }: DeleteDataDialogProps) {
  const dialogRef = useFocusTrap<HTMLDivElement>(onCancel)

  return (
    <div
      className="fixed inset-0 z-50 flex min-h-screen items-center justify-center bg-slate-900/50 px-4 py-8"
      onClick={onCancel}
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="delete-data-dialog-title"
        onClick={(event) => event.stopPropagation()}
        className="w-full max-w-lg rounded-xl border border-slate-200 bg-white p-6 shadow-lg"
      >
        <h2 id="delete-data-dialog-title" className="text-lg font-semibold text-slate-900">
          Delete my data
        </h2>
        <p className="mt-2 text-sm text-slate-600">
          This permanently deletes all your Circuit data — submissions, the feedback Circuit
          generated, saved reports, and chat history — and can&apos;t be undone. Your account and
          email stay so you can keep using Circuit; only the data is removed.
        </p>

        {error && (
          <p role="alert" className="mt-3 text-sm text-red-600">
            {error}
          </p>
        )}

        <div className="mt-5 flex justify-end gap-3">
          <button
            type="button"
            onClick={onCancel}
            disabled={deleting}
            className="rounded-md border border-slate-300 px-3 py-2 text-sm font-semibold text-slate-700 transition-colors hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500 disabled:cursor-not-allowed disabled:opacity-40"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={onConfirm}
            disabled={deleting}
            className="rounded-md bg-red-600 px-3 py-2 text-sm font-semibold text-white transition-colors hover:bg-red-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500 disabled:cursor-not-allowed disabled:opacity-40"
          >
            {deleting ? 'Deleting…' : 'Yes, delete my data'}
          </button>
        </div>
      </div>
    </div>
  )
}
