"""
`chat_log`'s repo-layer SQL (PRD 4b § Turn-Level Logging) -- falsifying tests
written from spec, independent of the implementation.

Governing spec: refs/circuit-prds/v1/prd4b_chat_agent.md, § Turn-Level
Logging (line 87-91): "Every turn writes to `chat_log` synchronously with
delivery. User rows: role=user -- or `starter` when the turn came from a
starter chip -- content, created_at. Assistant rows: role=assistant, content,
cache_read_tokens, cache_write_tokens, created_at. `turn_index` is sequential
and zero-indexed." Also line 82 (Stream B): the terminal `message_complete`
SSE event "identifies the completed turn's `chat_log` row" -- the event's
`chat_log_id` field is the same UUID `app/chat/agent.py::process_message`
generates *before* calling `write_chat_turn` and passes through as the
`chat_log_id` argument, so the row `write_chat_turn` actually persists must
carry that exact id as its primary key, not a fresh one, or the id reported
to the client would dereference to nothing. PRD 9 line 167 (`chat_log`) and
line 264 (retention's null-and-preserve pattern) round out the column list.

Public interface under test: `app.db.repos.chat_log.write_chat_turn`, against
the real `chat_log` table in `app/db/schema.sql`.

`test_chat_agent_and_stream.py` already covers `process_message` end to end,
but patches `write_chat_turn` with `AsyncMock()` at every call site (its own
fixture docstring says so) -- so the actual INSERT this function runs has
zero coverage anywhere in the suite before this file. A mock trivially
"honors" whatever `chat_log_id` is passed in; only a real round-trip through
Postgres can falsify whether the SQL actually uses it as the row's `id`
instead of the column's `gen_random_uuid()` default.

Requires a live Postgres reachable via `DATABASE_URL`, reusing conftest.py's
`pool_or_skip` convention (test_reviewer_log_error_detail_upsert.py,
test_submissions_repo_sql.py, test_rate_limit_atomic_sql.py).
Skips (not fails) when no such Postgres is reachable.
"""
from __future__ import annotations

from uuid import uuid4

import pytest

from app.db.repos.chat_log import write_chat_turn
from app.db.repos.submissions import create_submission
from app.models.input import RawSubmissionInput
from tests.conftest import pool_or_skip

# Behavior under test lives in Postgres's own SQL evaluation, so it runs against a
# real database (circuit-ci in CI, issue #70), not a mock. See conftest.pool_or_skip.
pytestmark = pytest.mark.db


@pytest.fixture
async def _submission():
    """A real `submissions` row to satisfy `chat_log.request_id`'s FK, torn
    down (cascading to any `chat_log` rows written against it) after the test."""
    pool = await pool_or_skip()
    inp = RawSubmissionInput(request_id=uuid4(), user_id=uuid4(), pasted_text="some analysis text")
    await create_submission(pool, inp, validated=True)
    yield pool, inp.request_id
    await pool.execute("DELETE FROM submissions WHERE request_id = $1", inp.request_id)


@pytest.mark.asyncio
async def test_write_chat_turn_persists_all_fields_including_caller_supplied_id(_submission):
    """The exact contract Stream A/B's `message_complete` event relies on: the
    id `process_message` generates and reports to the client must be the same
    id the persisted row actually carries."""
    pool, request_id = _submission
    chat_log_id = uuid4()

    returned_id = await write_chat_turn(
        pool, request_id, turn_index=1, role="assistant", content="here's the answer",
        chat_log_id=chat_log_id,
        cache_read_tokens=42,
        cache_write_tokens=7,
        prompt_hash="abc123def456",
    )

    assert returned_id == chat_log_id, "must return the caller-supplied id, not a fresh one"
    row = await pool.fetchrow("SELECT * FROM chat_log WHERE id = $1", chat_log_id)
    assert row is not None, (
        "the row must actually be stored under the caller-supplied id -- otherwise the "
        "chat_log_id reported in the SSE message_complete event dereferences to nothing"
    )
    assert row["request_id"] == request_id
    assert row["turn_index"] == 1
    assert row["role"] == "assistant"
    assert row["content"] == "here's the answer"
    assert row["cache_read_tokens"] == 42
    assert row["cache_write_tokens"] == 7
    assert row["prompt_hash"] == "abc123def456"
    assert row["created_at"] is not None


@pytest.mark.asyncio
async def test_write_chat_turn_generates_a_fresh_id_and_returns_it_when_omitted(_submission):
    """User/starter turns are written without a pre-minted `chat_log_id`
    (`app/chat/agent.py` calls `write_chat_turn(pool, state.request_id,
    user_turn_index, source, user_content)` with no id kwarg) -- the function
    must mint one itself and hand it back, not leave the row unreachable."""
    pool, request_id = _submission

    returned_id = await write_chat_turn(pool, request_id, turn_index=0, role="user", content="what does this mean?")

    assert returned_id is not None
    row = await pool.fetchrow("SELECT request_id, role, content FROM chat_log WHERE id = $1", returned_id)
    assert row is not None
    assert row["role"] == "user"
    assert row["content"] == "what does this mean?"


@pytest.mark.asyncio
async def test_write_chat_turn_leaves_optional_columns_null_when_not_provided(_submission):
    """A plain user turn per PRD 4b's spec ('User rows: role=user ... content,
    created_at') carries no cache-token counts or prompt_hash -- those are
    assistant-only fields (PRD 9: 'prompt_hash TEXT -- ... assistant turns
    only, NULL for user/starter')."""
    pool, request_id = _submission

    returned_id = await write_chat_turn(pool, request_id, turn_index=0, role="user", content="a question")

    row = await pool.fetchrow(
        "SELECT cache_read_tokens, cache_write_tokens, prompt_hash FROM chat_log WHERE id = $1",
        returned_id,
    )
    assert row["cache_read_tokens"] is None
    assert row["cache_write_tokens"] is None
    assert row["prompt_hash"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["user", "assistant", "starter"])
async def test_write_chat_turn_persists_each_chat_role_value(_submission, role):
    """PRD 4b names all three `chat_role` values (user, assistant, and
    'starter when the turn came from a starter chip') as turns that actually
    get written -- none of them may be rejected by the enum column."""
    pool, request_id = _submission

    returned_id = await write_chat_turn(pool, request_id, turn_index=0, role=role, content="turn content")

    persisted_role = await pool.fetchval("SELECT role FROM chat_log WHERE id = $1", returned_id)
    assert persisted_role == role


@pytest.mark.asyncio
async def test_write_chat_turn_sequential_turns_stay_independent_rows(_submission):
    """Zero-indexed, sequential `turn_index` per PRD 4b -- two turns in the
    same conversation must land as two distinct rows, neither one
    overwriting the other."""
    pool, request_id = _submission

    first_id = await write_chat_turn(pool, request_id, turn_index=0, role="user", content="first turn")
    second_id = await write_chat_turn(pool, request_id, turn_index=1, role="assistant", content="second turn")

    assert first_id != second_id
    count = await pool.fetchval("SELECT count(*) FROM chat_log WHERE request_id = $1", request_id)
    assert count == 2

    first_row = await pool.fetchrow("SELECT turn_index, content FROM chat_log WHERE id = $1", first_id)
    second_row = await pool.fetchrow("SELECT turn_index, content FROM chat_log WHERE id = $1", second_id)
    assert first_row["turn_index"] == 0 and first_row["content"] == "first turn"
    assert second_row["turn_index"] == 1 and second_row["content"] == "second turn"
