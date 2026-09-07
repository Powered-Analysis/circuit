import { useCallback, useState } from 'react'

import { apiUrl, getAuthHeaders } from '../lib/api'

export type ChatVoteValue = 'up' | 'down' | 'none'

interface UseChatMessageVoteOptions {
  requestId: string
  chatLogId: string
}

export interface UseChatMessageVoteResult {
  vote: ChatVoteValue
  /** A `/api/feedback` request is in flight — callers disable the controls to avoid a double-vote race. */
  pending: boolean
  error: string | null
  /** Clicking the currently-active vote clears it (sends "none" to the server). */
  castVote: (clicked: 'up' | 'down') => Promise<void>
}

const VOTE_FAILURE_MESSAGE = "Couldn't save your feedback — try again."

/** Per-chat-message thumbs up/down against `POST /api/feedback` (PRD 10 § Follow-Up Conversation Interface, PRD 4b). */
export function useChatMessageVote({ requestId, chatLogId }: UseChatMessageVoteOptions): UseChatMessageVoteResult {
  const [vote, setVote] = useState<ChatVoteValue>('none')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const castVote = useCallback(
    async (clicked: 'up' | 'down') => {
      if (pending) return
      const previous = vote
      const next: ChatVoteValue = vote === clicked ? 'none' : clicked
      setVote(next)
      setError(null)
      setPending(true)

      try {
        const headers = await getAuthHeaders()
        const response = await fetch(apiUrl('/api/feedback'), {
          method: 'POST',
          headers: { ...headers, 'Content-Type': 'application/json' },
          body: JSON.stringify({
            target_type: 'chat_message',
            request_id: requestId,
            vote: next,
            chat_log_id: chatLogId,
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
    [pending, vote, requestId, chatLogId],
  )

  return { vote, pending, error, castVote }
}
