import { useCallback, useEffect, useRef, useState } from 'react'

import { apiUrl, getAuthHeaders } from '../lib/api'
import { supabase } from '../lib/supabase'
import { GENERIC_CHAT_ERROR_MESSAGE } from './constants'
import type {
  ChatDeltaPayload,
  ChatErrorPayload,
  ChatMessage,
  ChatMessageCompletePayload,
  ChatMessageSource,
  ChatSessionStatus,
} from './types'

interface UseChatOptions {
  sessionId: string
  requestId: string
}

export interface UseChatResult {
  messages: ChatMessage[]
  status: ChatSessionStatus
  chatError: string | null
  startersVisible: boolean
  sendMessage: (content: string, source: ChatMessageSource) => Promise<void>
  /** Clears the server-side chat context and the local thread, restoring the starters. */
  resetChat: () => Promise<void>
}

async function resolveAccessToken(): Promise<string | null> {
  if (!supabase) return null
  const { data } = await supabase.auth.getSession()
  return data.session?.access_token ?? null
}

/** Follow-up chat over Stream B (PRD 10 § Follow-Up Conversation Interface, PRD 4b). */
export function useChat({ sessionId, requestId }: UseChatOptions): UseChatResult {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [status, setStatus] = useState<ChatSessionStatus>('active')
  const [chatError, setChatError] = useState<string | null>(null)
  const [startersVisible, setStartersVisible] = useState(true)
  const pendingAssistantIdRef = useRef<string | null>(null)

  useEffect(() => {
    let cancelled = false
    let eventSource: EventSource | null = null

    async function connect() {
      const token = await resolveAccessToken()
      if (cancelled) return

      const base = apiUrl(`/api/sessions/${sessionId}/stream`)
      const url = token ? `${base}?access_token=${encodeURIComponent(token)}` : base
      eventSource = new EventSource(url)

      eventSource.addEventListener('delta', (event) => {
        const payload = JSON.parse((event as MessageEvent).data) as ChatDeltaPayload
        const pendingId = pendingAssistantIdRef.current
        if (!pendingId) return
        setMessages((current) =>
          current.map((message) =>
            message.id === pendingId ? { ...message, content: message.content + payload.text } : message,
          ),
        )
      })

      eventSource.addEventListener('message_complete', (event) => {
        const payload = JSON.parse((event as MessageEvent).data) as ChatMessageCompletePayload
        const pendingId = pendingAssistantIdRef.current
        pendingAssistantIdRef.current = null
        if (pendingId) {
          setMessages((current) =>
            current.map((message) =>
              message.id === pendingId
                ? { ...message, chatLogId: payload.chat_log_id, streaming: false }
                : message,
            ),
          )
        }
        setStatus('active')
      })

      // A server-sent `event: error` and a native EventSource transport error
      // both dispatch here with type "error". Only the server-sent one is a
      // MessageEvent carrying a JSON `.data` string — a transport hiccup (e.g.
      // a dropped connection the browser is silently retrying) has none, and
      // per PRD 10 must NOT flip the session to expired; only a 404 from the
      // POST below does that.
      eventSource.addEventListener('error', (event) => {
        if (!(event instanceof MessageEvent) || typeof event.data !== 'string') return
        let payload: ChatErrorPayload
        try {
          payload = JSON.parse(event.data)
        } catch {
          return
        }
        const pendingId = pendingAssistantIdRef.current
        pendingAssistantIdRef.current = null
        if (pendingId) {
          setMessages((current) => current.filter((message) => message.id !== pendingId))
        }
        setChatError(payload.message)
        setStatus('active')
      })
    }

    void connect()

    // Closing here is the server's eviction trigger (PRD 4b Session Lifecycle) —
    // covers both unmount on page navigation and the panel unmounting when the
    // user starts a new submission.
    return () => {
      cancelled = true
      eventSource?.close()
    }
  }, [sessionId, requestId])

  const sendMessage = useCallback(
    async (content: string, source: ChatMessageSource) => {
      const trimmed = content.trim()
      if (!trimmed || status !== 'active') return

      // The placeholder is created synchronously, before the fetch, because the
      // backend's POST returns 202 and fires the reply as a detached task with
      // no ordering guarantee relative to the fetch resolving — a `delta` can
      // arrive while we're still awaiting the response. Creating the pending
      // assistant message (and the ref the delta/message_complete listeners key
      // off) up front means no reply is ever silently dropped.
      const pendingId = crypto.randomUUID()
      pendingAssistantIdRef.current = pendingId

      setChatError(null)
      setStartersVisible(false)
      setMessages((current) => [
        ...current,
        { id: crypto.randomUUID(), role: 'user', content: trimmed, chatLogId: null, streaming: false },
        { id: pendingId, role: 'assistant', content: '', chatLogId: null, streaming: true },
      ])
      setStatus('streaming')

      function rollbackPending() {
        pendingAssistantIdRef.current = null
        setMessages((current) => current.filter((message) => message.id !== pendingId))
      }

      try {
        const headers = await getAuthHeaders()
        const response = await fetch(apiUrl(`/api/sessions/${sessionId}/messages`), {
          method: 'POST',
          headers: { ...headers, 'Content-Type': 'application/json' },
          body: JSON.stringify({ content: trimmed, source }),
        })

        if (response.status === 404) {
          rollbackPending()
          setStatus('expired')
          return
        }
        if (!response.ok) {
          rollbackPending()
          setChatError(GENERIC_CHAT_ERROR_MESSAGE)
          setStatus('active')
          return
        }
        // Success — the placeholder is already in place; deltas fill it in.
      } catch {
        rollbackPending()
        setChatError(GENERIC_CHAT_ERROR_MESSAGE)
        setStatus('active')
      }
    },
    [sessionId, status],
  )

  const resetChat = useCallback(async () => {
    // Only from an idle session — the UI hides/disables the control while a
    // reply streams, but guard here too so a stray call can't clear mid-turn.
    if (status !== 'active') return

    try {
      const headers = await getAuthHeaders()
      const response = await fetch(apiUrl(`/api/sessions/${sessionId}/reset`), {
        method: 'POST',
        headers,
      })
      if (response.status === 404) {
        // Session died server-side — same terminal state as a 404 on send.
        setStatus('expired')
        return
      }
      if (!response.ok) {
        setChatError(GENERIC_CHAT_ERROR_MESSAGE)
        return
      }
    } catch {
      setChatError(GENERIC_CHAT_ERROR_MESSAGE)
      return
    }

    // Server context is cleared — reset the panel to a fresh conversation with
    // the starters back (PRD 10 "Start a new chat"; Nicky's decision on PR #116).
    // The report above is untouched; prior turns are intentionally not preserved.
    pendingAssistantIdRef.current = null
    setMessages([])
    setChatError(null)
    setStartersVisible(true)
  }, [sessionId, status])

  return { messages, status, chatError, startersVisible, sendMessage, resetChat }
}
