import { useCallback, useState } from 'react'

import { apiUrl, getAuthHeaders } from '../lib/api'
import type { ReviewerCategory } from './types'

export type FindingVoteValue = 'up' | 'down' | 'none'

interface UseFindingVoteOptions {
  requestId: string
  category: ReviewerCategory
  findingIndex: number
}

export interface UseFindingVoteResult {
  vote: FindingVoteValue
  /** A `/api/feedback` request is in flight — callers disable the controls to avoid a double-vote race. */
  pending: boolean
  error: string | null
  /** Clicking the currently-active vote clears it (sends "none" to the server). */
  castVote: (clicked: 'up' | 'down') => Promise<void>
}

const VOTE_FAILURE_MESSAGE = "Couldn't save your feedback — try again."

/** Per-finding thumbs up/down against `POST /api/feedback` (PRD 10 § Report UI). */
export function useFindingVote({ requestId, category, findingIndex }: UseFindingVoteOptions): UseFindingVoteResult {
  const [vote, setVote] = useState<FindingVoteValue>('none')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const castVote = useCallback(
    async (clicked: 'up' | 'down') => {
      if (pending) return
      const previous = vote
      const next: FindingVoteValue = vote === clicked ? 'none' : clicked
      setVote(next)
      setError(null)
      setPending(true)

      try {
        const headers = await getAuthHeaders()
        const response = await fetch(apiUrl('/api/feedback'), {
          method: 'POST',
          headers: { ...headers, 'Content-Type': 'application/json' },
          body: JSON.stringify({
            target_type: 'finding',
            request_id: requestId,
            vote: next,
            reviewer_category: category,
            finding_index: findingIndex,
          }),
        })
        if (!response.ok) {
          setVote(previous)
          setError(VOTE_FAILURE_MESSAGE)
        }
      } catch {
        setVote(previous)
        setError(VOTE_FAILURE_MESSAGE)
      } finally {
        setPending(false)
      }
    },
    [pending, vote, requestId, category, findingIndex],
  )

  return { vote, pending, error, castVote }
}
