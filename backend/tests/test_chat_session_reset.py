"""
POST /api/sessions/{id}/reset ("Start a new chat", PRD 10 § Follow-Up) —
falsifying tests written from spec, independent of the implementation.

Governing spec: refs/circuit-prds/v1/prd10_web_application_ui.md, § Follow-Up
(line 120): '"Start a new chat" control — clears the current conversation and
begins a fresh chat grounded in the same report; the starter chips reappear
in the refreshed chat. Prior chats are not preserved for the user — once a
new chat starts, earlier turns are no longer accessible in the UI (rows
already written to `chat_log` remain logged per PRD 9).' Line 85 (§ Follow-Up
dead-session note) and PRD 4b generalize the 404-on-dead-session contract to
"the same terminal state as sending a message to one" — i.e. `/reset` and
`/messages` share the 404 shape.

Governing issue: #23 ("C13: Frontend 4 - chat, history, account settings"),
PRD 10. `/reset` is new backend surface added by PR #116 ("Add PRD 10
follow-up chat interface and session-expired state"); `app/api/sessions.py`
and `app/dispatcher/session_store.py` had zero prior test coverage.

Exercised by calling the route handler and `SessionState.reset_chat()`
directly (same convention as `test_feedback_endpoint.py`) — no TestClient,
no real Postgres pool. The end-to-end test mocks the Anthropic streaming
call at the `client.messages.stream` boundary (the streaming equivalent of
the `messages.create` boundary convention), never deeper.
"""
from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api.sessions import reset_session
from app.auth import AuthenticatedUser
from app.chat import agent as agent_mod
from app.dispatcher.session_store import SessionState, SessionStore
from app.models.output import AssembledReport, ContextReviewerResult, ContextStatus, Verdict


def _user(user_id=None) -> AuthenticatedUser:
    return AuthenticatedUser(user_id=user_id or uuid4(), email="user@example.com")


def _context_result() -> ContextReviewerResult:
    return ContextReviewerResult(
        context_approved=True,
        analysis_domain="marketing",
        analysis_type="regression",
        reasoning_summary="stubbed for test",
        status=ContextStatus.success,
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
        latency_ms=1,
        reviewer_backend="stub",
    )


def _report(request_id) -> AssembledReport:
    return AssembledReport(
        request_id=request_id,
        session_id="sess-1",
        verdict=Verdict.good_to_go,
        finding_count=0,
        highest_severity=None,
        findings=[],
        findings_by_category={},
        unavailable_categories=[],
        permalink="/reports/sess-1",
    )


def _state(session_id="sess-1") -> SessionState:
    request_id = uuid4()
    return SessionState(
        session_id=session_id,
        request_id=request_id,
        user_id=uuid4(),
        context_result=_context_result(),
        reviewer_results={},
        report=_report(request_id),
    )


# ── Dead session: /reset shares the 404 contract with /messages ─────────────

@pytest.mark.asyncio
async def test_reset_404s_for_unknown_session_id():
    """PRD 10: a dead session gets 'the same terminal state as sending a
    message to one' — /reset must 404, not silently no-op."""
    store = SessionStore()
    with patch("app.api.sessions.session_store", store):
        with pytest.raises(HTTPException) as exc_info:
            await reset_session("does-not-exist", _user())

    assert exc_info.value.status_code == 404


# ── Reset clears the conversation but keeps the session grounded in the same report ──

@pytest.mark.asyncio
async def test_reset_clears_chat_history_and_returns_204():
    """PRD 10: 'clears the current conversation' — chat_history must be empty
    afterward, and the call succeeds (204) rather than 202/200."""
    state = _state()
    state.chat_history.extend(
        [
            {"role": "user", "content": "what does this finding mean?"},
            {"role": "assistant", "content": "it means X."},
        ]
    )
    store = SessionStore()
    store.put(state)

    with patch("app.api.sessions.session_store", store):
        response = await reset_session(state.session_id, _user(state.user_id))

    assert response.status_code == 204
    assert state.chat_history == []


@pytest.mark.asyncio
async def test_reset_keeps_the_session_grounded_in_the_same_report():
    """PRD 10: reset 'begins a fresh chat grounded in the same report' — the
    session is not evicted and its report/context are untouched, only the
    conversation is cleared."""
    state = _state()
    state.chat_history.append({"role": "user", "content": "hello"})
    original_report = state.report
    original_context = state.context_result
    store = SessionStore()
    store.put(state)

    with patch("app.api.sessions.session_store", store):
        await reset_session(state.session_id, _user(state.user_id))

    assert store.get(state.session_id) is state
    assert state.report is original_report
    assert state.context_result is original_context


# ── Falsifying: cleared history must actually reach the LLM call, not just the field ──

class _FakeStream:
    def __init__(self, text: str, stop_reason: str = "end_turn"):
        self._text = text
        self._stop_reason = stop_reason

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def _gen(self):
        yield self._text

    @property
    def text_stream(self):
        return self._gen()

    async def get_final_message(self):
        return SimpleNamespace(
            usage=SimpleNamespace(cache_read_input_tokens=0, cache_creation_input_tokens=0),
            stop_reason=self._stop_reason,
        )


@pytest.mark.asyncio
async def test_reset_then_new_message_sends_only_the_fresh_turn_to_the_llm():
    """A field clear is not the same as a behavior change: this confirms
    `process_message` actually builds its API request from the (now-empty)
    `chat_history`, so a reset genuinely starts a fresh conversation for the
    LLM rather than merely tidying UI state that nothing reads."""
    state = _state()
    state.chat_history.extend(
        [
            {"role": "user", "content": "earlier question"},
            {"role": "assistant", "content": "earlier answer"},
        ]
    )
    state.reset_chat()
    assert state.chat_history == []

    captured_messages = {}

    class _FakeMessages:
        def stream(self, **kwargs):
            captured_messages["messages"] = kwargs["messages"]
            return _FakeStream("a fresh reply")

    fake_client = SimpleNamespace(messages=_FakeMessages())

    with patch.object(agent_mod, "get_pool", AsyncMock(return_value=object())), \
         patch.object(agent_mod, "build_anthropic_client", lambda: fake_client), \
         patch.object(agent_mod, "write_chat_turn", AsyncMock()):
        await agent_mod.process_message(state, "a brand new question")

    assert captured_messages["messages"] == [
        {"role": "user", "content": "a brand new question"}
    ]
