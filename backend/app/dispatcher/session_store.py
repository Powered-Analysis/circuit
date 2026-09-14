"""In-memory session state for Phase 3 chat. Evicted on SSE connection close."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from uuid import UUID

from app.models.output import AssembledReport, ContextReviewerResult, ReviewerResult


@dataclass
class SessionState:
    session_id: str
    request_id: UUID
    context_result: ContextReviewerResult
    reviewer_results: dict
    report: AssembledReport
    user_id: UUID | None = None
    chat_history: list[dict] = field(default_factory=list)
    # Queue for streaming chat responses back over SSE Stream B
    response_queue: asyncio.Queue = field(default_factory=asyncio.Queue)
    turn_index: int = 0

    def reset_chat(self) -> None:
        """Drop the LLM-visible conversation so a "Start a new chat" begins fresh on
        the same report (PRD 10 § Follow-Up). ``turn_index`` and the ``chat_log`` audit
        trail are intentionally left monotonic/intact — the DB keeps the full record;
        only the in-memory context window the agent sees is cleared."""
        self.chat_history.clear()


class SessionStore:
    def __init__(self) -> None:
        self._sessions: dict[str, SessionState] = {}

    def put(self, state: SessionState) -> None:
        self._sessions[state.session_id] = state

    def get(self, session_id: str) -> SessionState | None:
        return self._sessions.get(session_id)

    def evict(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)

    def __len__(self) -> int:
        return len(self._sessions)


# Module-level singleton shared across all route handlers in the process
session_store = SessionStore()
