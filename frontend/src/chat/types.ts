export type ChatRole = 'user' | 'assistant'

export interface ChatMessage {
  id: string
  role: ChatRole
  content: string
  chatLogId: string | null
  streaming: boolean
}

export type ChatMessageSource = 'user' | 'starter'

/** Stream B `delta` event payload (`app/api/sessions.py`, streamed from `app/chat/agent.py`). */
export interface ChatDeltaPayload {
  text: string
}

/** Stream B `message_complete` event payload — the terminal event of one assistant turn. */
export interface ChatMessageCompletePayload {
  chat_log_id: string
  turn_index: number
  finish_reason: string
  cache_read_tokens: number
  cache_write_tokens: number
}

/** Stream B app-level `error` event payload (e.g. `code: "chat_turn_failed"`). */
export interface ChatErrorPayload {
  code: string
  message: string
}

/**
 * `active` — idle, ready to send. `streaming` — a response is in flight over
 * the SSE channel, input disabled. `expired` — the session died server-side
 * (PRD 10 § Error Handling "Session expired"); only a new submission restores
 * follow-up chat.
 */
export type ChatSessionStatus = 'active' | 'streaming' | 'expired'
