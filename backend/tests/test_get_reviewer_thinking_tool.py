"""
`get_reviewer_thinking` chat tool + thinking-summary capture/persistence
(PRD 4b) — falsifying tests written from spec, independent of the
implementation.

Governing spec: refs/circuit-prds/v1/prd4b_chat_agent.md:
  - "Thinking-Summary Retrieval" (line 58-61): "Thinking summaries load on
    demand: the agent calls the scoped get_reviewer_thinking(category) tool
    only when a user asks how a conclusion was reached... The tool reads
    only reviewer_log.thinking_summary, only for the current session's
    request_id, only for one of the seven reviewer categories." And: "a
    user turn becomes a short tool loop (call -> tool_result -> final
    answer) — still one conversational turn to the user."
  - Non-Goals (line 30): "get_reviewer_thinking(category) — scoped to the
    current session's request_id and the seven reviewer categories... No
    arbitrary SQL, no other tables, no cross-session access, no writes."
  - Terminology (line 61): a thinking summary is distinct from a reasoning
    summary — "a summarized account of the model's reasoning process."

Governing issue: #188 ("Implement get_reviewer_thinking(category) chat
tool"), whose three-part Ask maps directly to the three sections below:
  1. Capture — `extract_thinking_summary` (app/reviewers/_critique_base.py).
  2. Persist — `thinking_summary` column + repo writes
     (app/db/repos/reviewer_log.py, app/db/repos/context_log.py,
     app/db/schema.sql).
  3. Retrieve — `read_reviewer_thinking` (app/db/repos/reviewer_log.py) and
     the chat agent's tool loop (app/chat/agent.py).

Mocked at the `client.messages.stream` boundary for the agent-level tests
(same convention as test_chat_agent_and_stream.py) and at the
`pool.acquire()`/connection boundary for the repo-level tests (same
convention as test_review_notices_english_portion.py's `_FakeConn`/
`_FakePool`) — never deeper. No TestClient, no real Postgres pool.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.chat import agent as agent_mod
from app.db.repos.context_log import write_context_log
from app.db.repos.reviewer_log import read_reviewer_thinking, write_reviewer_log
from app.dispatcher.session_store import SessionState
from app.models.output import (
    AssembledReport,
    ContextReviewerResult,
    ContextStatus,
    ReviewerCategory,
    ReviewerResult,
    ReviewerStatus,
    Verdict,
)
from app.reviewers._critique_base import extract_thinking_summary


# ── shared fakes (mirrors test_review_notices_english_portion.py) ───────────

class _FakeConn:
    def __init__(self, fetchrow_result=None) -> None:
        self.execute = AsyncMock()
        self.fetchrow = AsyncMock(return_value=fetchrow_result)


class _FakeAcquire:
    def __init__(self, conn: _FakeConn) -> None:
        self._conn = conn

    async def __aenter__(self) -> _FakeConn:
        return self._conn

    async def __aexit__(self, *exc) -> bool:
        return False


class _FakePool:
    def __init__(self, fetchrow_result=None) -> None:
        self.conn = _FakeConn(fetchrow_result)

    def acquire(self) -> _FakeAcquire:
        return _FakeAcquire(self.conn)


# ── 1. Capture: extract_thinking_summary ─────────────────────────────────────

def test_extract_thinking_summary_joins_multiple_blocks_and_skips_others():
    """PRD 4b Terminology: the thinking summary is 'a summarized account of
    the model's reasoning process' — a response can carry more than one
    thinking block plus non-thinking content (text, tool_use); only the
    thinking blocks' text may end up in the captured summary."""
    response = SimpleNamespace(
        content=[
            SimpleNamespace(type="thinking", thinking="First, I checked the sample size."),
            SimpleNamespace(type="text", text="The measurement finding is..."),
            SimpleNamespace(type="thinking", thinking="Then I compared it to the stated population."),
        ]
    )

    summary = extract_thinking_summary(response)

    assert summary == (
        "First, I checked the sample size.\n\nThen I compared it to the stated population."
    )


def test_extract_thinking_summary_returns_none_when_no_thinking_blocks():
    """Falsifies a summary being fabricated when the model returned no
    thinking block at all (e.g. `thinking={"display": "summarized"}` still
    yields empty thinking text per the implementation's own docstring)."""
    response = SimpleNamespace(
        content=[SimpleNamespace(type="text", text="The measurement finding is...")]
    )

    assert extract_thinking_summary(response) is None


def test_extract_thinking_summary_treats_whitespace_only_blocks_as_absent():
    """A thinking block with only whitespace text must not produce a
    non-None-but-empty summary that would then read back as 'present' to a
    caller checking `if result.thinking_summary`."""
    response = SimpleNamespace(
        content=[SimpleNamespace(type="thinking", thinking="   \n  ")]
    )

    assert extract_thinking_summary(response) is None


# ── 2. Persist: thinking_summary reaches the DB write ────────────────────────

def _reviewer_result(**overrides) -> ReviewerResult:
    defaults = dict(
        category=ReviewerCategory.dgp,
        status=ReviewerStatus.success,
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
        latency_ms=1,
        reviewer_backend="stub",
    )
    defaults.update(overrides)
    return ReviewerResult(**defaults)


@pytest.mark.asyncio
async def test_write_reviewer_log_persists_thinking_summary_distinct_from_reasoning_summary():
    """Issue #188 Persist step: 'the corresponding write in
    app/db/repos/reviewer_log.py' — falsifies the write silently dropping
    thinking_summary while still writing reasoning_summary. Uses distinct
    sentinel strings so the assertion can't pass by column-position
    coincidence."""
    pool = _FakePool()
    result = _reviewer_result(
        reasoning_summary="REASONING-SENTINEL-711",
        thinking_summary="THINKING-SENTINEL-822",
    )

    await write_reviewer_log(pool, result, uuid4())

    call_args = pool.conn.execute.call_args.args
    assert "REASONING-SENTINEL-711" in call_args
    assert "THINKING-SENTINEL-822" in call_args


def _context_result(**overrides) -> ContextReviewerResult:
    defaults = dict(
        context_approved=True,
        reasoning_summary="ctx reasoning",
        status=ContextStatus.success,
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
        latency_ms=1,
        reviewer_backend="stub",
    )
    defaults.update(overrides)
    return ContextReviewerResult(**defaults)


@pytest.mark.asyncio
async def test_write_context_log_persists_thinking_summary_as_audit_only_parallel():
    """PRD 4b: context_log's thinking_summary is 'an audit-only parallel' to
    reviewer_log's — still must actually be written, not silently no-opped."""
    pool = _FakePool()
    result = _context_result(
        reasoning_summary="CTX-REASONING-SENTINEL-901",
        thinking_summary="CTX-THINKING-SENTINEL-902",
    )

    await write_context_log(pool, result, uuid4())

    call_args = pool.conn.execute.call_args.args
    assert "CTX-REASONING-SENTINEL-901" in call_args
    assert "CTX-THINKING-SENTINEL-902" in call_args


def _schema_sql() -> str:
    path = Path(__file__).resolve().parents[1] / "app" / "db" / "schema.sql"
    return path.read_text()


@pytest.mark.parametrize("table", ["reviewer_log", "context_log"])
def test_schema_declares_thinking_summary_column_and_additive_migration(table):
    """CLAUDE.md's migration convention: 'additive migrations go at the
    bottom as ALTER TABLE ... ADD COLUMN IF NOT EXISTS' so existing databases
    upgrade in place. Falsifies the column existing only in the fresh-create
    body (breaking upgrade-in-place on a live DB) or only in the migration
    (breaking a fresh `psql -f schema.sql` run)."""
    schema = _schema_sql()

    table_match = re.search(rf"CREATE TABLE IF NOT EXISTS {table}\s*\((.*?)\n\);", schema, re.DOTALL)
    assert table_match, f"table {table!r} not found in schema.sql"
    assert "thinking_summary" in table_match.group(1), (
        f"{table}'s CREATE TABLE body is missing the thinking_summary column"
    )

    assert re.search(
        rf"ALTER TABLE\s+{table}\s+ADD COLUMN IF NOT EXISTS\s+thinking_summary\s+TEXT", schema
    ), (
        f"{table} is missing the additive `ALTER TABLE ... ADD COLUMN IF NOT EXISTS "
        "thinking_summary TEXT` migration required for upgrading a pre-existing database"
    )


# ── 3. Retrieve: read_reviewer_thinking scoping ──────────────────────────────

@pytest.mark.asyncio
async def test_read_reviewer_thinking_scopes_query_to_request_id_and_category():
    """PRD 4b Non-Goals: the tool 'reads only reviewer_log.thinking_summary'
    scoped to 'the current session's request_id and the seven reviewer
    categories' — falsifies a query that ignores either scoping key (which
    would leak another session's thinking summary)."""
    pool = _FakePool(fetchrow_result={"thinking_summary": "a detailed reasoning trace"})
    request_id = uuid4()

    result = await read_reviewer_thinking(pool, request_id, "dgp")

    assert result == "a detailed reasoning trace"
    call_args = pool.conn.fetchrow.call_args.args
    assert request_id in call_args
    assert "dgp" in call_args


@pytest.mark.asyncio
async def test_read_reviewer_thinking_returns_none_when_no_row_matches():
    """No matching (request_id, category) row — e.g. a category that failed
    before ever writing reviewer_log — must return None, not raise or
    fabricate placeholder text (that's the caller's job)."""
    pool = _FakePool(fetchrow_result=None)

    result = await read_reviewer_thinking(pool, uuid4(), "outliers")

    assert result is None


# ── 4. Retrieve: _resolve_reviewer_thinking tool-call handling ───────────────

@pytest.mark.asyncio
async def test_resolve_reviewer_thinking_rejects_a_category_outside_the_seven(monkeypatch):
    """PRD 4b Non-Goals: 'scoped to... one of the seven reviewer categories.'
    A model that hallucinates or is coerced into requesting an out-of-scope
    category value must not reach the database at all."""
    fake_read = AsyncMock()
    monkeypatch.setattr(agent_mod, "read_reviewer_thinking", fake_read)

    result = await agent_mod._resolve_reviewer_thinking(
        pool=object(), request_id=uuid4(), tool_input={"category": "raw_sql_injection"}
    )

    assert "not one of Circuit's seven reviewer categories" in result
    fake_read.assert_not_called()


@pytest.mark.asyncio
async def test_resolve_reviewer_thinking_reports_when_none_on_record(monkeypatch):
    """A valid category with no persisted thinking_summary (e.g. the
    reviewer was unavailable) must get a plain 'none on record' answer, not
    an empty string or an exception surfaced to the user."""
    monkeypatch.setattr(agent_mod, "read_reviewer_thinking", AsyncMock(return_value=None))

    result = await agent_mod._resolve_reviewer_thinking(
        pool=object(), request_id=uuid4(), tool_input={"category": "outliers"}
    )

    assert "No thinking summary is on record" in result


# ── 5. Retrieve: the chat agent's bounded tool loop ──────────────────────────

def _context_reviewer_result() -> ContextReviewerResult:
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


def _state() -> SessionState:
    request_id = uuid4()
    return SessionState(
        session_id="sess-1",
        request_id=request_id,
        context_result=_context_reviewer_result(),
        reviewer_results={},
        report=_report(request_id),
    )


class _FakeToolStream:
    def __init__(self, text: str, stop_reason: str, content=None):
        self._text = text
        self._stop_reason = stop_reason
        self._content = content or []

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
            content=self._content,
        )


@pytest.mark.asyncio
async def test_thinking_tool_round_trip_stays_one_turn_and_ignores_injected_request_id(monkeypatch):
    """PRD 4b: 'a user turn becomes a short tool loop (call -> tool_result ->
    final answer) — still one conversational turn to the user.' Falsifies
    (a) the tool round-trip being logged as extra chat_log turns, and (b) the
    tool being scoped by anything other than the session's own request_id —
    a tool_input carrying a spoofed 'request_id' must be ignored, since
    _resolve_reviewer_thinking is only ever called with the session's actual
    request_id (Non-Goals: no cross-session access)."""
    state = _state()

    responses = [
        _FakeToolStream(
            "",
            stop_reason="tool_use",
            content=[
                SimpleNamespace(
                    type="tool_use",
                    id="toolu_1",
                    input={"category": "dgp", "request_id": "not-the-real-session"},
                )
            ],
        ),
        _FakeToolStream("Here's how the DGP reviewer reasoned about it.", stop_reason="end_turn"),
    ]
    call_log: list[dict] = []

    class _FakeMessages:
        def stream(self, **kwargs):
            call_log.append(kwargs)
            return responses[len(call_log) - 1]

    fake_client = SimpleNamespace(messages=_FakeMessages())
    fake_read = AsyncMock(return_value="It compared the reported N against the raw counts.")

    monkeypatch.setattr(agent_mod, "get_pool", AsyncMock(return_value=object()))
    monkeypatch.setattr(agent_mod, "build_anthropic_client", lambda: fake_client)
    fake_write = AsyncMock()
    monkeypatch.setattr(agent_mod, "write_chat_turn", fake_write)
    monkeypatch.setattr(agent_mod, "read_reviewer_thinking", fake_read)

    await agent_mod.process_message(state, "How did the DGP reviewer reach that conclusion?")

    # Exactly one user turn + one assistant turn, despite the internal tool round trip.
    assert fake_write.await_count == 2

    # Scoped strictly to the session's own request_id, never the tool input's.
    fake_read.assert_awaited_once()
    awaited_args = fake_read.await_args.args
    assert state.request_id in awaited_args
    assert "not-the-real-session" not in awaited_args

    # First round offered the tool; final round's answer is the round-2 text.
    assert "tools" in call_log[0]
    assert "".join(state.chat_history[-1]["content"]) == "Here's how the DGP reviewer reasoned about it."


@pytest.mark.asyncio
async def test_thinking_tool_loop_terminates_once_the_tool_is_withheld(monkeypatch):
    """Falsifies an unbounded tool loop: even a model that keeps requesting
    get_reviewer_thinking on every round must be forced to a final answer
    once the implementation stops offering the tool, and the turn must still
    complete normally (one assistant chat_log write, no hang, no
    exception)."""
    state = _state()
    call_log: list[dict] = []

    class _StubbornToolMessages:
        def stream(self, **kwargs):
            call_log.append(kwargs)
            if "tools" in kwargs:
                return _FakeToolStream(
                    "",
                    stop_reason="tool_use",
                    content=[
                        SimpleNamespace(
                            type="tool_use", id=f"toolu_{len(call_log)}", input={"category": "dgp"}
                        )
                    ],
                )
            return _FakeToolStream("Final answer, no tool available.", stop_reason="end_turn")

    fake_client = SimpleNamespace(messages=_StubbornToolMessages())

    monkeypatch.setattr(agent_mod, "get_pool", AsyncMock(return_value=object()))
    monkeypatch.setattr(agent_mod, "build_anthropic_client", lambda: fake_client)
    fake_write = AsyncMock()
    monkeypatch.setattr(agent_mod, "write_chat_turn", fake_write)
    monkeypatch.setattr(agent_mod, "read_reviewer_thinking", AsyncMock(return_value="some thinking"))

    await agent_mod.process_message(state, "Keep explaining how you reasoned.")

    # Bounded: the implementation's own round cap plus the forced final round.
    assert len(call_log) == agent_mod._MAX_THINKING_TOOL_ROUNDS + 1
    assert "tools" not in call_log[-1]
    assert fake_write.await_count == 2
    assert "".join(state.chat_history[-1]["content"]) == "Final answer, no tool available."
