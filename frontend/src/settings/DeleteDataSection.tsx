import { useEffect, useState } from 'react'

import { DeleteDataDialog } from './DeleteDataDialog'
import { useDeleteData } from './useDeleteData'

/** Self-service "Delete my data" control (PRD 10 §129, PRD 9 §292 / Q9-1/Q9-2). */
export function DeleteDataSection() {
  const { status, error, deleteData } = useDeleteData()
  const [confirmOpen, setConfirmOpen] = useState(false)

  useEffect(() => {
    if (status === 'done') {
      setConfirmOpen(false)
    }
  }, [status])

  if (status === 'done') {
    return <p role="status" className="text-sm text-emerald-600">Your data has been permanently deleted.</p>
  }

  return (
    <>
      <p className="text-sm text-slate-600">
        Deleting your data permanently removes your submissions, the feedback Circuit generated,
        saved reports, and chat history. This can&apos;t be undone. We keep a minimal email
        record so you can keep using Circuit.
      </p>
      <button
        type="button"
        onClick={() => setConfirmOpen(true)}
        className="mt-3 rounded-md bg-red-600 px-3 py-1.5 text-sm font-semibold text-white transition-colors hover:bg-red-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
      >
        Delete my data
      </button>

      {confirmOpen && (
        <DeleteDataDialog
          onConfirm={async () => {
            await deleteData()
          }}
          onCancel={() => {
            if (status !== 'deleting') setConfirmOpen(false)
          }}
          deleting={status === 'deleting'}
          error={error}
        />
      )}
    </>
  )
}
