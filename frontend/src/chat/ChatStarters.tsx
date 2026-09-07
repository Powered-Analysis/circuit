import { CHAT_STARTERS } from './constants'

interface ChatStartersProps {
  onSelect: (text: string) => void
  disabled: boolean
}

/** Four static starter chips (PRD 10 § Follow-Up Conversation Interface). */
export function ChatStarters({ onSelect, disabled }: ChatStartersProps) {
  return (
    <div className="flex flex-wrap gap-2" role="group" aria-label="Suggested questions">
      {CHAT_STARTERS.map((starter) => (
        <button
          key={starter.key}
          type="button"
          disabled={disabled}
          onClick={() => onSelect(starter.text)}
          className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-600 transition-colors hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {starter.text}
        </button>
      ))}
    </div>
  )
}
