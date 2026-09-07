import { useState } from 'react'

import { COPIED_LABEL, COPY_LABEL } from './constants'
import { useChatMessageVote } from './useChatMessageVote'
import type { ChatMessage as ChatMessageType } from './types'

interface ChatMessageProps {
  message: ChatMessageType
  requestId: string
}

function ThumbUpIcon() {
  return (
    <svg viewBox="0 0 20 20" aria-hidden="true" className="h-3.5 w-3.5">
      <path
        d="M7 8.5V17h7.7a1.5 1.5 0 001.45-1.14l1.2-5A1.5 1.5 0 0015.9 9H12l.6-3.3a1.4 1.4 0 00-2.5-1.1L7 8.5z"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.3"
        strokeLinejoin="round"
      />
      <path d="M4 8.5h3V17H4z" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round" />
    </svg>
  )
}

function ThumbDownIcon() {
  return (
    <svg viewBox="0 0 20 20" aria-hidden="true" className="h-3.5 w-3.5 rotate-180">
      <path
        d="M7 8.5V17h7.7a1.5 1.5 0 001.45-1.14l1.2-5A1.5 1.5 0 0015.9 9H12l.6-3.3a1.4 1.4 0 00-2.5-1.1L7 8.5z"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.3"
        strokeLinejoin="round"
      />
      <path d="M4 8.5h3V17H4z" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round" />
    </svg>
  )
}

interface VoteButtonProps {
  direction: 'up' | 'down'
  active: boolean
  disabled: boolean
  onClick: () => void
}

function VoteButton({ direction, active, disabled, onClick }: VoteButtonProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-pressed={active}
      aria-label={direction === 'up' ? 'Mark this response as helpful' : 'Mark this response as not helpful'}
      className={`flex h-6 w-6 items-center justify-center rounded-md border transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500 disabled:cursor-not-allowed disabled:opacity-50 ${
        active
          ? 'border-slate-900 bg-slate-900 text-white'
          : 'border-slate-200 text-slate-400 hover:bg-slate-100 hover:text-slate-600'
      }`}
    >
      {direction === 'up' ? <ThumbUpIcon /> : <ThumbDownIcon />}
    </button>
  )
}

interface AssistantControlsProps {
  requestId: string
  chatLogId: string
  content: string
}

function AssistantControls({ requestId, chatLogId, content }: AssistantControlsProps) {
  const { vote, pending, error, castVote } = useChatMessageVote({ requestId, chatLogId })
  const [copied, setCopied] = useState(false)

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(content)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1500)
    } catch {
      // Clipboard permission denied/unavailable — low-stakes, text stays selectable on the page.
    }
  }

  return (
    <div className="mt-2 flex flex-wrap items-center gap-2">
      <button
        type="button"
        onClick={() => void handleCopy()}
        className="rounded-md border border-slate-200 px-2 py-1 text-xs font-medium text-slate-500 transition-colors hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
      >
        {copied ? COPIED_LABEL : COPY_LABEL}
      </button>
      <VoteButton direction="up" active={vote === 'up'} disabled={pending} onClick={() => void castVote('up')} />
      <VoteButton direction="down" active={vote === 'down'} disabled={pending} onClick={() => void castVote('down')} />
      {error && (
        <span role="alert" className="text-xs text-red-600">
          {error}
        </span>
      )}
    </div>
  )
}

export function ChatMessage({ message, requestId }: ChatMessageProps) {
  const isUser = message.role === 'user'

  return (
    <div className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}>
      <div
        className={`max-w-[85%] rounded-lg px-4 py-2.5 text-sm ${
          isUser ? 'bg-slate-900 text-white' : 'border border-slate-200 bg-white text-slate-700'
        }`}
      >
        <p className="whitespace-pre-wrap break-words">
          {message.content}
          {message.streaming && (
            <span aria-hidden="true" className="ml-0.5 inline-block animate-pulse">
              ▍
            </span>
          )}
        </p>
        {!isUser && message.chatLogId && (
          <AssistantControls requestId={requestId} chatLogId={message.chatLogId} content={message.content} />
        )}
      </div>
    </div>
  )
}
