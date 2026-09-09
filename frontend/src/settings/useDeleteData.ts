import { useCallback, useState } from 'react'

import { apiUrl, getAuthHeaders, readErrorDetail } from '../lib/api'

export type DeleteDataStatus = 'idle' | 'deleting' | 'done'

export interface UseDeleteDataResult {
  status: DeleteDataStatus
  error: string | null
  deleteData: () => Promise<void>
}

const DELETE_FAILURE_MESSAGE = 'Something went wrong deleting your data. Please try again.'

/** Self-service `DELETE /api/account/data` (PRD 10 §129, PRD 9 §292 / Q9-1/Q9-2). */
export function useDeleteData(): UseDeleteDataResult {
  const [status, setStatus] = useState<DeleteDataStatus>('idle')
  const [error, setError] = useState<string | null>(null)

  const deleteData = useCallback(async () => {
    if (status === 'deleting') return
    setStatus('deleting')
    setError(null)

    try {
      const headers = await getAuthHeaders()
      const response = await fetch(apiUrl('/api/account/data'), {
        method: 'DELETE',
        headers,
      })

      if (response.ok) {
        setStatus('done')
        return
      }

      setStatus('idle')
      setError((await readErrorDetail(response)) ?? DELETE_FAILURE_MESSAGE)
    } catch {
      setStatus('idle')
      setError(DELETE_FAILURE_MESSAGE)
    }
  }, [status])

  return { status, error, deleteData }
}
