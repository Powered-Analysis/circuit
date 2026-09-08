import { useState } from 'react'

import { COPIED_LABEL, COPY_LABEL } from './constants'
import type { ChatMessage as ChatMessageType } from './types'

interface ChatMessageProps {
  message: ChatMessageType
}

/**
 * Copies the assistant's reply text to the clipboard and flashes a transient
 * "Copied" confirmation (PRD 10 § Follow-Up — per-message copy). Rendered only
 * once the reply has finished streaming (see `chatLogId` gate below).
 */
function CopyButton({ content }: { content: string }) {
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
    <button
      type="button"
      onClick={() => void handleCopy()}
      className="mt-2 rounded-md border border-slate-200 px-2 py-1 text-xs font-medium text-slate-500 transition-colors hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
    >
      {copied ? COPIED_LABEL : COPY_LABEL}
    </button>
  )
}

export function ChatMessage({ message }: ChatMessageProps) {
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
        {!isUser && message.chatLogId && <CopyButton content={message.content} />}
      </div>
    </div>
  )
}
