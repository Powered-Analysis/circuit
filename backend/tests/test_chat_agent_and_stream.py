"""
Chat agent (PRD 4b) + SSE Stream B session routes (`app/api/sessions.py`) —
falsifying tests written from spec, independent of the implementation.

Governing spec: refs/circuit-prds/v1/prd4b_chat_agent.md:
  - "Session Context Loading" (line 54): the chat agent's only window into the
    submission is the context reviewer's in-memory output, the reviewer
    reasoning summaries, and the assembled report — including categories
    dropped for schema errors or timeouts.
  - "Response Generation" (line 72): request is a stable cacheable prefix —
    system prompt, then the session context block — with the `cache_control`
    breakpoint "at the end of the session context block"; nothing volatile
    may appear before it.
  - "Prompt Caching" (line 99): "1-hour cache TTL (not the 5-minute
    default)".
  - "Turn-Level Logging" (line 87): "Every turn writes to `chat_log`
    synchronously with delivery... `turn_index` is sequential and
    zero-indexed", user rows logged with role=user or role=starter "when the
    turn came from a starter chip".
  - Edge case "Empty/trivial messages" (line 123): "respond by asking for
    clarification, not erroring".
  - "Session Lifecycle" (line 93-96): session ends "keyed to SSE channel
    close on every close path"; PRD 4 defines the dead-session terminal state
    generalized to /messages and /stream alike (see test_chat_session_reset.py
    for the /reset leg of this same contract).

Governing issue: #23 ("C13: Frontend 4 - chat, history, account settings").
`app/chat/agent.py` (`process_message`, `_build_context_block`) and
`app/api/sessions.py` (`send_message`, `chat_stream`) are PRD 4b/PRD 4's
backend surface — introduced across PR #116 and earlier chat-dispatch work,
with zero prior test coverage beyond the `/reset` route
(`test_chat_session_reset.py`). This file covers the two remaining routes
plus `process_message`'s request-building, logging, and error-handling
mechanics — the "Stream B still has near-zero coverage" gap flagged in the
test-debt backlog (issue #43) after PR #116's SDET run.

Mocked at the `client.messages.stream` boundary — same convention as
`test_chat_session_reset.py` — never deeper. No TestClient, no real Postgres
pool; route handlers and `process_message` are called directly.
"""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api.sessions import MessageBody, chat_stream, send_message
from app.auth import AuthenticatedUser
from app.config import settings
from app.chat import agent as agent_mod
from app.chat.agent import _BLANK_MESSAGE_CLARIFICATION, _PROMPT_HASH
from app.dispatcher.session_store import SessionState, SessionStore
from app.models.output import (
    AssembledReport,
    ContextReviewerResult,
    ContextStatus,
    Finding,
    ReviewerCategory,
    ReviewerResult,
    ReviewerStatus,
    Severity,
    UnavailableCategory,
    Verdict,
)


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


def _state(session_id="sess-1", reviewer_results=None) -> SessionState:
    request_id = uuid4()
    return SessionState(
        session_id=session_id,
        request_id=request_id,
        user_id=uuid4(),
        context_result=_context_result(),
        reviewer_results=reviewer_results or {},
        report=_report(request_id),
    )


def _reviewer_result(status: ReviewerStatus, **kwargs) -> ReviewerResult:
    return ReviewerResult(
        category=kwargs.pop("category", ReviewerCategory.measurement),
        status=status,
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
        latency_ms=1,
        reviewer_backend="stub",
        **kwargs,
    )


class _FakeStream:
    def __init__(self, text: str, stop_reason: str = "end_turn", cache_read=0, cache_write=0):
        self._text = text
        self._stop_reason = stop_reason
        self._cache_read = cache_read
        self._cache_write = cache_write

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
            usage=SimpleNamespace(
                cache_read_input_tokens=self._cache_read,
                cache_creation_input_tokens=self._cache_write,
            ),
            stop_reason=self._stop_reason,
        )


def _patched_agent(fake_stream_factory, captured=None):
    """Patches get_pool/build_anthropic_client/write_chat_turn on agent_mod,
    capturing the kwargs passed to `messages.stream` if `captured` is given."""
    captured = captured if captured is not None else {}

    class _FakeMessages:
        def stream(self, **kwargs):
            captured["kwargs"] = kwargs
            return fake_stream_factory()

    fake_client = SimpleNamespace(messages=_FakeMessages())
    return (
        patch.object(agent_mod, "get_pool", AsyncMock(return_value=object())),
        patch.object(agent_mod, "build_anthropic_client", lambda: fake_client),
        patch.object(agent_mod, "write_chat_turn", AsyncMock()),
    )


# ── The Anthropic request itself (PRD 4b chat surface / XC-4) ──────────────

@pytest.mark.asyncio
async def test_chat_turn_sends_the_prd4b_anthropic_request_contract():
    """Gap B on the chat surface: the chat turn must run on Sonnet (settings.chat_model,
    NOT the reviewers' Opus), offer the get_reviewer_thinking tool, mark the session-
    context block with a 1-hour cache_control TTL (PRD 4b Prompt Caching -- not the
    5-minute default), and send NO temperature. A silent model swap or a lost 1h cache
    breakpoint would pass every other chat test."""
    state = _state()
    captured: dict = {}
    p_pool, p_client, p_log = _patched_agent(lambda: _FakeStream("answer"), captured)
    with p_pool, p_client, p_log:
        await agent_mod.process_message(state, "explain the outliers finding")

    kwargs = captured["kwargs"]
    assert kwargs["model"] == settings.chat_model
    assert "temperature" not in kwargs
    assert any(t.get("name") == "get_reviewer_thinking" for t in kwargs.get("tools", [])), (
        "PRD 4b Thinking-Summary Retrieval: the chat turn must offer the get_reviewer_thinking tool"
    )
    ttls = [
        b["cache_control"].get("ttl")
        for b in kwargs["system"]
        if isinstance(b, dict) and b.get("cache_control")
    ]
    assert "1h" in ttls, f"PRD 4b Prompt Caching requires a 1-hour cache breakpoint; got ttls={ttls}"


# ── POST /api/sessions/{id}/messages ─────────────────────────────────────────

@pytest.mark.asyncio
async def test_send_message_404s_for_unknown_session_id():
    """PRD 4b Session Lifecycle: a dead session is a terminal state — /messages
    must 404, not silently accept a message nobody will ever see answered."""
    store = SessionStore()
    with patch("app.api.sessions.session_store", store):
        with pytest.raises(HTTPException) as exc_info:
            await send_message("does-not-exist", MessageBody(content="hi"), _user())

    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_send_message_returns_202_and_fires_process_message_in_the_background():
    """PRD 4b: response streams back over Stream B's GET channel, so /messages
    itself must return immediately (202) rather than waiting on the LLM call,
    and it must still actually schedule the turn — a 202 that fires nothing
    would silently drop the user's message."""
    state = _state()
    store = SessionStore()
    store.put(state)
    fake_process = AsyncMock()

    with patch("app.api.sessions.session_store", store), \
         patch("app.api.sessions.process_message", fake_process):
        response = await send_message(state.session_id, MessageBody(content="hi there"), _user(state.user_id))
        assert response.status_code == 202
        assert fake_process.await_count == 0  # not awaited synchronously within the request
        await asyncio.sleep(0)  # let the scheduled task actually run

    fake_process.assert_awaited_once_with(state, "hi there", source="user")


@pytest.mark.asyncio
async def test_send_message_propagates_starter_source_for_chat_log_role():
    """PRD 4b Chat Starters: starter-chip and 'Chat about this finding' turns
    are 'logged to chat_log with role = starter' — the request body's
    `source` field must reach `process_message` unchanged, not be coerced to
    the default 'user'."""
    state = _state()
    store = SessionStore()
    store.put(state)
    fake_process = AsyncMock()

    with patch("app.api.sessions.session_store", store), \
         patch("app.api.sessions.process_message", fake_process):
        await send_message(
            state.session_id,
            MessageBody(content="Where should I focus first?", source="starter"),
            _user(state.user_id),
        )
        await asyncio.sleep(0)

    fake_process.assert_awaited_once_with(state, "Where should I focus first?", source="starter")


# ── GET /api/sessions/{id}/stream ────────────────────────────────────────────

@pytest.mark.asyncio
async def test_chat_stream_404s_for_unknown_session_id():
    """PRD 4b Session Lifecycle: the persistent SSE channel must 404 for a
    session that no longer exists (post-restart or already evicted)."""
    store = SessionStore()
    with patch("app.api.sessions.session_store", store):
        with pytest.raises(HTTPException) as exc_info:
            await chat_stream("does-not-exist", _user())

    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_chat_stream_evicts_session_when_the_channel_closes():
    """PRD 4b Session Lifecycle: 'Eviction is implemented once, server-side,
    keyed to SSE channel close on every close path.' A client disconnect
    (or the server closing the channel) must evict the in-memory session so
    it doesn't leak, and a subsequent lookup must see it gone."""
    state = _state()
    store = SessionStore()
    store.put(state)
    state.response_queue.put_nowait("event: delta\ndata: {}\n\n")

    with patch("app.api.sessions.session_store", store):
        response = await chat_stream(state.session_id, _user(state.user_id))
        first_chunk = await response.body_iterator.__anext__()
        assert first_chunk == "event: delta\ndata: {}\n\n"
        assert store.get(state.session_id) is not None  # still alive mid-stream

        await response.body_iterator.aclose()

    assert store.get(state.session_id) is None


# ── process_message: empty/trivial messages ──────────────────────────────────

@pytest.mark.asyncio
async def test_empty_message_gets_a_clarification_without_calling_the_llm():
    """PRD 4b Edge Cases: 'Empty/trivial messages — respond by asking for
    clarification, not erroring.' No API call should be made at all."""
    state = _state()
    turn_index_before = state.turn_index

    class _ExplodingMessages:
        def stream(self, **kwargs):
            raise AssertionError("the LLM must not be called for a blank message")

    fake_client = SimpleNamespace(messages=_ExplodingMessages())
    delivered = []
    orig_put = state.response_queue.put

    async def _capture(item):
        delivered.append(item)
        await orig_put(item)

    with patch.object(agent_mod, "get_pool", AsyncMock(return_value=object())), \
         patch.object(agent_mod, "build_anthropic_client", lambda: fake_client), \
         patch.object(agent_mod, "write_chat_turn", AsyncMock()) as fake_write, \
         patch.object(state.response_queue, "put", _capture):
        await agent_mod.process_message(state, "   ")

    delta_payloads = [
        json.loads(item.split("data: ", 1)[1]) for item in delivered if item.startswith("event: delta")
    ]
    assert any(p["text"] == _BLANK_MESSAGE_CLARIFICATION for p in delta_payloads)
    # user turn + assistant clarification turn = two sequential, zero-gap indices
    assert state.turn_index == turn_index_before + 2
    user_call, assistant_call = fake_write.await_args_list
    assert user_call.args[2] == turn_index_before
    assert assistant_call.args[2] == turn_index_before + 1
    assert assistant_call.args[3] == "assistant"
    assert assistant_call.args[4] == _BLANK_MESSAGE_CLARIFICATION


# ── process_message: request shape (cache breakpoint, turn logging) ─────────

@pytest.mark.asyncio
async def test_cache_control_breakpoint_is_only_on_the_context_block():
    """PRD 4b Response Generation: 'the cache_control breakpoint sits at the
    end of the session context block' — the system prompt block itself must
    NOT carry cache_control (only the context block, which is last)."""
    state = _state()
    captured = {}
    patches = _patched_agent(lambda: _FakeStream("an answer"), captured)

    with patches[0], patches[1], patches[2]:
        await agent_mod.process_message(state, "what does this finding mean?")

    system_blocks = captured["kwargs"]["system"]
    assert len(system_blocks) == 2
    assert "cache_control" not in system_blocks[0]
    assert system_blocks[1]["cache_control"] == {"type": "ephemeral", "ttl": "1h"}


@pytest.mark.asyncio
async def test_cache_ttl_is_one_hour_not_the_five_minute_default():
    """PRD 4b Prompt Caching: '1-hour cache TTL (not the 5-minute default)' —
    falsifies against silently reverting to the SDK default `ttl: "5m"`."""
    state = _state()
    captured = {}
    patches = _patched_agent(lambda: _FakeStream("an answer"), captured)

    with patches[0], patches[1], patches[2]:
        await agent_mod.process_message(state, "another question")

    assert captured["kwargs"]["system"][1]["cache_control"]["ttl"] == "1h"


@pytest.mark.asyncio
async def test_assistant_turn_logs_prompt_hash_and_cache_token_counts():
    """PRD 4b Turn-Level Logging + Prompt Caching: assistant rows must carry
    `cache_read_tokens`/`cache_write_tokens` ('Track via chat_log.
    cache_read_tokens and cache_write_tokens') and the CLAUDE.md prompt_hash
    convention, sourced from the API response's usage block."""
    state = _state()
    patches = _patched_agent(lambda: _FakeStream("an answer", cache_read=42, cache_write=7))

    with patches[0], patches[1] as _, patches[2] as fake_write:
        await agent_mod.process_message(state, "a question")

    assistant_call = fake_write.await_args_list[1]
    assert assistant_call.kwargs["cache_read_tokens"] == 42
    assert assistant_call.kwargs["cache_write_tokens"] == 7
    assert assistant_call.kwargs["prompt_hash"] == _PROMPT_HASH


@pytest.mark.asyncio
async def test_finish_reason_is_length_when_the_model_hits_max_tokens():
    """PRD 4b doesn't silently mask truncation: `message_complete.finish_reason`
    must distinguish a natural stop from hitting `max_tokens`."""
    state = _state()
    delivered = []
    orig_put = state.response_queue.put

    async def _capture(item):
        delivered.append(item)
        await orig_put(item)

    patches = _patched_agent(lambda: _FakeStream("truncated answ", stop_reason="max_tokens"))

    with patches[0], patches[1], patches[2], \
         patch.object(state.response_queue, "put", _capture):
        await agent_mod.process_message(state, "a long question")

    complete_events = [d for d in delivered if "message_complete" in d]
    assert len(complete_events) == 1
    assert '"finish_reason": "length"' in complete_events[0]


@pytest.mark.asyncio
async def test_finish_reason_is_stop_for_a_natural_completion():
    state = _state()
    delivered = []
    orig_put = state.response_queue.put

    async def _capture(item):
        delivered.append(item)
        await orig_put(item)

    patches = _patched_agent(lambda: _FakeStream("a complete answer", stop_reason="end_turn"))

    with patches[0], patches[1], patches[2], \
         patch.object(state.response_queue, "put", _capture):
        await agent_mod.process_message(state, "a question")

    complete_events = [d for d in delivered if "message_complete" in d]
    assert '"finish_reason": "stop"' in complete_events[0]


# ── process_message: failure path ────────────────────────────────────────────

@pytest.mark.asyncio
async def test_llm_failure_pops_the_user_turn_and_never_logs_an_assistant_row():
    """Falsifies the exact bug the implementation's own comment warns about:
    a failed turn must not leave the user's message in `chat_history` (else
    the API's same-role-collapse would silently merge it into the next turn),
    and since there is no assistant reply, `write_chat_turn` must be called
    exactly once (the user turn), never for a nonexistent assistant turn."""
    state = _state()

    class _ExplodingMessages:
        def stream(self, **kwargs):
            raise RuntimeError("simulated Anthropic API failure")

    fake_client = SimpleNamespace(messages=_ExplodingMessages())
    delivered = []
    orig_put = state.response_queue.put

    async def _capture(item):
        delivered.append(item)
        await orig_put(item)

    turn_index_before = state.turn_index

    with patch.object(agent_mod, "get_pool", AsyncMock(return_value=object())), \
         patch.object(agent_mod, "build_anthropic_client", lambda: fake_client), \
         patch.object(agent_mod, "write_chat_turn", AsyncMock()) as fake_write, \
         patch.object(state.response_queue, "put", _capture):
        await agent_mod.process_message(state, "will this fail?")

    assert state.chat_history == []  # user message popped, not left orphaned
    assert fake_write.await_count == 1  # only the user turn was logged
    error_events = [d for d in delivered if "chat_turn_failed" in d]
    assert len(error_events) == 1
    # turn_index must not advance for the never-produced assistant turn
    assert state.turn_index == turn_index_before + 1


# ── _build_context_block: grounding (PRD 4b Session Context Loading) ────────

def test_context_block_distinguishes_no_findings_inconclusive_and_unavailable():
    """PRD 4b: 'For categories with no findings: explain the reviewer's
    reasoning rather than saying nothing was found' / 'For inconclusive
    categories... say plainly that the category could not be assessed' /
    'For failed/timed-out categories: acknowledge unavailability' — the
    context block the agent is grounded on must carry distinguishable status
    text for each, not collapse them into one generic phrase."""
    reviewer_results = {
        ReviewerCategory.measurement: _reviewer_result(
            ReviewerStatus.no_findings,
            category=ReviewerCategory.measurement,
            reasoning_summary="Sample size and metric definitions checked out.",
        ),
        ReviewerCategory.dgp: _reviewer_result(
            ReviewerStatus.inconclusive,
            category=ReviewerCategory.dgp,
            reasoning_summary="No sampling methodology was described.",
        ),
        ReviewerCategory.outliers: _reviewer_result(
            ReviewerStatus.timeout,
            category=ReviewerCategory.outliers,
        ),
        ReviewerCategory.missing_data: _reviewer_result(
            ReviewerStatus.success,
            category=ReviewerCategory.missing_data,
            findings=[
                Finding(
                    error_category=ReviewerCategory.missing_data,
                    severity=Severity.critical,
                    title="Missing revenue values concentrated in Q4",
                    remediation_outlook="unclear",
                    not_fixable=True,
                    evidence="12% of rows have a null revenue field",
                    explanation="Missingness is concentrated in Q4",
                    next_step="Ask the analyst for the missingness mechanism",
                )
            ],
        ),
    }
    state = _state(reviewer_results=reviewer_results)

    block = agent_mod._build_context_block(state)

    assert "Status: no findings" in block
    assert "Sample size and metric definitions checked out." in block
    assert "Status: inconclusive" in block
    assert "could not be assessed" in block
    assert "Status: unavailable (timeout)" in block
    assert "12% of rows have a null revenue field" in block
    assert "not fixable" in block


# ── _build_context_block: report-derived grounding (issue #254 / PR #256) ───
# Issue #254's suggested fix (c): "take severity counts from the report
# structure, not from the model's own tally" — case 16 of the C38 smoke test
# had the chat agent hand-tally 4 critical/10 standard against a true 5/9.
# The `_report()` helper above always builds a zero-finding, zero-unavailable
# report, so none of the lines these tests pin were exercised by any existing
# test.

def _finding(severity: Severity, category: ReviewerCategory = ReviewerCategory.measurement) -> Finding:
    return Finding(
        error_category=category,
        severity=severity,
        title="stub finding",
        remediation_outlook="unclear",
        evidence="stub evidence",
        explanation="stub explanation",
        next_step="stub next step",
    )


def _report_with(
    findings=None, inconclusive_categories=None, unavailable_categories=None
) -> AssembledReport:
    findings = findings or []
    return AssembledReport(
        request_id=uuid4(),
        session_id="sess-1",
        verdict=Verdict.needs_revision,
        finding_count=len(findings),
        highest_severity=None,
        findings=findings,
        findings_by_category={},
        inconclusive_categories=inconclusive_categories or [],
        unavailable_categories=unavailable_categories or [],
        permalink="/reports/sess-1",
    )


def test_context_block_severity_counts_are_computed_from_findings_not_asserted():
    """Issue #254 case 16: the report had 5 Critical / 9 Standard, but the
    chat agent's answer said '4 total' / '10 total' and misfiled one
    Critical as Standard. The fix moved this into a report-derived line the
    agent is told to use verbatim — this pins the line's arithmetic against
    a report whose severities are NOT evenly split, so a swapped or
    off-by-one count would be caught."""
    report = _report_with(
        findings=[
            _finding(Severity.critical),
            _finding(Severity.critical),
            _finding(Severity.critical),
            _finding(Severity.standard),
            _finding(Severity.standard),
        ]
    )
    state = _state()
    state.report = report

    block = agent_mod._build_context_block(state)

    assert "Findings by severity — critical: 3, standard: 2" in block


def test_context_block_severity_counts_are_zero_for_a_clean_report():
    state = _state()
    state.report = _report_with(findings=[])

    block = agent_mod._build_context_block(state)

    assert "Findings by severity — critical: 0, standard: 0" in block


def test_context_block_names_report_level_inconclusive_categories():
    """Distinct from the per-reviewer 'Status: inconclusive' text asserted
    above — this is the REPORT SUMMARY-level rollup the system prompt's
    COMPLETENESS AND VERIFICATION rule tells the agent to check before a
    prioritization/communication answer (issue #254 case 12)."""
    state = _state()
    state.report = _report_with(inconclusive_categories=[ReviewerCategory.dgp])

    block = agent_mod._build_context_block(state)

    assert "Inconclusive categories (insufficient information to assess): dgp" in block


def test_context_block_omits_inconclusive_and_unavailable_lines_when_none():
    state = _state()
    state.report = _report_with()

    block = agent_mod._build_context_block(state)

    assert "Inconclusive categories" not in block
    assert "Unavailable categories" not in block


def test_context_block_names_report_level_unavailable_categories():
    """Issue #254 case 12: Measurement and Size and Variance had failed for
    that submission, and the 'where should I focus first?' answer never
    mentioned it. This is the report-level rollup line the agent is told to
    check, independent of any one reviewer_results entry."""
    state = _state()
    state.report = _report_with(
        unavailable_categories=[
            UnavailableCategory(category=ReviewerCategory.measurement, reason="timeout"),
            UnavailableCategory(category=ReviewerCategory.size_and_variance, reason="timeout"),
        ]
    )

    block = agent_mod._build_context_block(state)

    assert "Unavailable categories (technical failure): measurement, size_and_variance" in block
