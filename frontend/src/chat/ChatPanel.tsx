import { useEffect, useRef } from 'react'

import { ChatInput } from './ChatInput'
import { ChatMessage } from './ChatMessage'
import { ChatStarters } from './ChatStarters'
import { CHAT_SESSION_EXPIRED_MESSAGE, START_NEW_CHAT_LABEL } from './constants'
import { useChat } from './useChat'

interface ChatPanelProps {
  sessionId: string
  requestId: string
}

/**
 * Orchestrates the post-report follow-up chat: thread, starters, input, the
 * "Start a new chat" reset, and the session-expired state (PRD 10 § Follow-Up
 * Conversation Interface). Rendered in the report view's sticky right-hand
 * column (see ReportView); stays visually subordinate to the report at ~30%
 * width, single column. Outer placement/spacing is the parent column's concern,
 * so no margin here.
 */
export function ChatPanel({ sessionId, requestId }: ChatPanelProps) {
  const { messages, status, chatError, startersVisible, sendMessage, resetChat } = useChat({
    sessionId,
    requestId,
  })
  const threadEndRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    threadEndRef.current?.scrollIntoView({ block: 'nearest' })
  }, [messages])

  const isExpired = status === 'expired'
  const inputDisabled = status !== 'active'
  // Offered once there's a conversation to clear; hidden when the session has
  // expired (a fresh chat needs a live session — there the user starts a new review).
  const canStartNewChat = messages.length > 0 && !isExpired

  return (
    <section aria-labelledby="chat-heading" className="rounded-lg border border-slate-200 bg-slate-50/60 p-5">
      <div className="flex items-center justify-between gap-2">
        <h2 id="chat-heading" className="text-sm font-semibold text-slate-900">
          Follow-up
        </h2>
        {canStartNewChat && (
          <button
            type="button"
            onClick={() => void resetChat()}
            disabled={inputDisabled}
            className="rounded-md px-2 py-1 text-xs font-medium text-slate-500 transition-colors hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {START_NEW_CHAT_LABEL}
          </button>
        )}
      </div>

      {messages.length > 0 && (
        <div className="mt-4 space-y-3">
          {messages.map((message) => (
            <ChatMessage key={message.id} message={message} />
          ))}
          <div ref={threadEndRef} />
        </div>
      )}

      {startersVisible && !isExpired && (
        <div className="mt-4">
          <ChatStarters disabled={inputDisabled} onSelect={(text) => void sendMessage(text, 'starter')} />
        </div>
      )}

      {chatError && (
        <p role="alert" className="mt-3 text-xs text-red-600">
          {chatError}
        </p>
      )}

      <div className="mt-4">
        {isExpired ? (
          <p role="status" className="rounded-md border border-slate-200 bg-white px-3 py-2 text-sm text-slate-600">
            {CHAT_SESSION_EXPIRED_MESSAGE}
          </p>
        ) : (
          <ChatInput disabled={inputDisabled} onSubmit={(content) => void sendMessage(content, 'user')} />
        )}
      </div>
    </section>
  )
}
