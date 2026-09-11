export const CHAT_INPUT_LABEL = 'Ask about this review'

export const CHAT_INPUT_PLACEHOLDER =
  'Ask about a finding, how to explain this result to others, or anything else about this report.'

export interface ChatStarter {
  key: string
  text: string
}

// Two result-level starters (PRD 10 § Follow-Up Conversation Interface, lines
// 110–112). Neither needs a "which finding?" turn: the verdict is explained by
// the deterministic summary subtext and per-finding questions enter via each
// card's "Chat about this finding" button (both PRD 10, tracked in #125), not
// by a starter. (Nicky's decision on PR #116, ratified in #123 / circuit-prds#32.)
/** Verbatim starter copy, in order (PRD 10 § Follow-Up Conversation Interface). */
export const CHAT_STARTERS: ChatStarter[] = [
  { key: 'focus', text: 'Where should I focus first?' },
  { key: 'communicate', text: 'How do I communicate about this result?' },
]

/**
 * Must say both things PRD 10 requires: the chat session has ended and can't
 * be resumed, and the report above is unaffected — it stays saved and
 * visible regardless of chat session state. Deliberately names no specific
 * cause (server restart, dropped connection, etc. all end a session the same
 * way from the user's perspective).
 */
export const CHAT_SESSION_EXPIRED_MESSAGE =
  "This chat session has ended and can't be resumed. Your report is still saved and visible above — start a new review if you'd like to keep asking questions."

// PRD 4b: canonical per-finding prompt template, owned by § Chat Starters.
export function buildFindingChatPrompt({
  category,
  severity,
  explanation,
}: {
  category: string
  severity: string
  explanation: string
}): string {
  return `The user would like to know more about this finding: ${category} (${severity}) — ${explanation}. Your response should include remediation steps.`
}

export const COPY_LABEL = 'Copy'
export const COPIED_LABEL = 'Copied'

/** Clears the conversation and brings the starters back (PRD 10 "Start a new chat"). */
export const START_NEW_CHAT_LABEL = 'Start a new chat'

export const GENERIC_CHAT_ERROR_MESSAGE = "Circuit couldn't send that message. Please try again."
