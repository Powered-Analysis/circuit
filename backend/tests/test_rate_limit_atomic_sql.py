"""
`rate_limits`' atomic check-and-increment SQL (PRD 8) -- falsifying tests
written from spec, independent of the implementation.

Governing spec: refs/circuit-prds/v1/prd8_rate_limiting_request_lifecycle.md

  - Technical Considerations: "Atomic check-and-increment is essential --
    implement via a single transactional SQL statement ... so concurrent
    submissions can't both pass the check. The lazy per-user reset lives
    inside this same statement, so the midnight-boundary race is resolved by
    the same atomicity."
  - Reset Logic: "when a user's `last_reset` predates the current UTC date,
    their effective `daily_used` is treated as 0 and the row is reset
    atomically with that request's own increment."
  - Edge Cases: "Multi-tab concurrent submit at the limit -- only the first
    transaction wins; subsequent tabs see the rate-limit error." /
    "Operator override mid-day -- new `daily_limit` applies immediately;
    user reload or next submit reflects the new cap."
  - User Goals: live remaining-count is a read-only view and must never
    itself consume a submission.

Issue #15 ("C04: PRD 8 rate limiting") acceptance criteria: "Atomic
check-and-increment against the existing `rate_limits` table, 10
reviews/user/day, an override path, and a remaining-count endpoint." This
file is scoped to the first item's actual SQL semantics -- the part every
prior SDET run on this backlog item (see issue #43) deferred as needing "no
established convention yet for testing asyncpg.Pool-backed repo functions."
That convention already existed by the time of those comments
(test_reviewer_log_error_detail_upsert.py, PR #154) and is reused here
verbatim via conftest.py's `pool_or_skip`; `test_rate_limit_dispatch.py` and
test_rate_limit_status_route.py cover the dispatcher/route layers with
`check_and_increment`/`get_status` mocked at the repo boundary, leaving the
actual SQL -- the `CASE`-gated `WHERE` clause, the lazy reset, and real
concurrent-connection behavior -- unverified until now.

Public interface under test: `app.db.repos.rate_limits.check_and_increment(pool,
user_id) -> RateLimitStatus | None` and `get_status(pool, user_id) ->
RateLimitStatus`, against the real `rate_limits` table in `app/db/schema.sql`
(no FK on `user_id`, so tests use throwaway random UUIDs with no parent row
needed).

Requires a live Postgres reachable via `DATABASE_URL` -- see conftest.py's
`pool_or_skip` docstring for why this can't be faithfully mocked. Skips (not
fails) when no such Postgres is reachable.
"""
from __future__ import annotations

import asyncio
from datetime import date, timedelta
from uuid import uuid4

import pytest

from app.db.repos.rate_limits import check_and_increment, get_status
from tests.conftest import pool_or_skip

# Behavior under test lives in Postgres's own SQL evaluation, so it runs against a
# real database (circuit-ci in CI, issue #70), not a mock. See conftest.pool_or_skip.
pytestmark = pytest.mark.db


async def _seed(pool, user_id, *, daily_limit=10, daily_used=0, last_reset: date | None = None):
    await pool.execute(
        """
        INSERT INTO rate_limits (user_id, daily_limit, daily_used, last_reset)
        VALUES ($1, $2, $3, COALESCE($4, CURRENT_DATE))
        """,
        user_id, daily_limit, daily_used, last_reset,
    )


async def _row(pool, user_id):
    return await pool.fetchrow(
        "SELECT daily_limit, daily_used, last_reset FROM rate_limits WHERE user_id = $1",
        user_id,
    )


@pytest.fixture
async def _cleanup():
    user_ids: list = []
    pool = await pool_or_skip()
    yield pool, user_ids
    if user_ids:
        await pool.execute("DELETE FROM rate_limits WHERE user_id = ANY($1::uuid[])", user_ids)


@pytest.mark.asyncio
async def test_check_and_increment_increments_and_returns_status_when_under_limit(_cleanup):
    pool, user_ids = _cleanup
    user_id = uuid4()
    user_ids.append(user_id)
    await _seed(pool, user_id, daily_limit=10, daily_used=3)

    status = await check_and_increment(pool, user_id)

    assert status is not None
    assert (status.limit, status.used, status.remaining) == (10, 4, 6), (
        "a request under the cap must increment daily_used by exactly one and "
        f"report the post-increment remaining count -- got {status!r}"
    )
    row = await _row(pool, user_id)
    assert row["daily_used"] == 4, "the increment must actually persist, not just the return value"


@pytest.mark.asyncio
async def test_check_and_increment_blocks_and_returns_none_at_limit(_cleanup):
    pool, user_ids = _cleanup
    user_id = uuid4()
    user_ids.append(user_id)
    await _seed(pool, user_id, daily_limit=10, daily_used=10)

    status = await check_and_increment(pool, user_id)

    assert status is None, (
        "PRD 8 Submission Handling: 'If daily_used >= daily_limit: reject' -- "
        f"a user already at cap must not be granted another submission, got {status!r}"
    )
    row = await _row(pool, user_id)
    assert row["daily_used"] == 10, (
        "a blocked request must not increment the counter -- the WHERE clause "
        "should have excluded this row from the UPDATE entirely"
    )


@pytest.mark.asyncio
async def test_check_and_increment_lazily_resets_stale_row_atomically_with_increment(_cleanup):
    pool, user_ids = _cleanup
    user_id = uuid4()
    user_ids.append(user_id)
    yesterday = date.today() - timedelta(days=1)
    # At cap under *yesterday's* count -- a naive `daily_used < daily_limit`
    # check with no reset would wrongly block this request.
    await _seed(pool, user_id, daily_limit=10, daily_used=10, last_reset=yesterday)

    status = await check_and_increment(pool, user_id)

    assert status is not None, (
        "PRD 8 Reset Logic: 'when a user's last_reset predates the current "
        "UTC date, their effective daily_used is treated as 0 and the row is "
        "reset atomically with that request's own increment' -- a stale "
        "at-cap row from a prior UTC day must not block today's first request"
    )
    assert (status.used, status.remaining) == (1, 9), (
        f"the reset and the increment must land in the same statement, "
        f"leaving daily_used at 1 (not 11, and not left at 10) -- got {status!r}"
    )
    row = await _row(pool, user_id)
    assert row["last_reset"] == date.today(), "last_reset must advance to today as part of the same atomic statement"


@pytest.mark.asyncio
async def test_operator_override_lowering_limit_takes_effect_immediately(_cleanup):
    pool, user_ids = _cleanup
    user_id = uuid4()
    user_ids.append(user_id)
    await _seed(pool, user_id, daily_limit=10, daily_used=5)

    # Operator override applied directly via SQL (PRD 8: "SQL update is the
    # only mechanism for changing daily_limit in v1").
    await pool.execute("UPDATE rate_limits SET daily_limit = 1 WHERE user_id = $1", user_id)

    status = await check_and_increment(pool, user_id)
    assert status is None, (
        "PRD 8 Edge Cases: 'Operator override mid-day -- new daily_limit "
        "applies immediately' -- a user already over a newly-lowered cap "
        f"must be blocked on their very next request, got {status!r}"
    )

    live = await get_status(pool, user_id)
    assert (live.limit, live.remaining) == (1, 0), (
        "the remaining-count endpoint must reflect the override immediately "
        f"too, not a cached pre-override value -- got {live!r}"
    )


@pytest.mark.asyncio
async def test_get_status_is_read_only_and_never_increments(_cleanup):
    pool, user_ids = _cleanup
    user_id = uuid4()
    user_ids.append(user_id)
    await _seed(pool, user_id, daily_limit=10, daily_used=3)

    first = await get_status(pool, user_id)
    second = await get_status(pool, user_id)

    assert (first.used, second.used) == (3, 3), (
        "PRD 8 User Goals: the live remaining-count is a read-only view -- "
        f"calling get_status must never itself consume a submission, got {first!r}, {second!r}"
    )
    row = await _row(pool, user_id)
    assert row["daily_used"] == 3


@pytest.mark.asyncio
async def test_get_status_self_registers_new_user_at_the_default_cap(_cleanup):
    pool, user_ids = _cleanup
    user_id = uuid4()
    user_ids.append(user_id)
    # No _seed call: this user has never been seen before.

    status = await get_status(pool, user_id)

    assert (status.limit, status.used, status.remaining) == (10, 0, 10), (
        f"a first-time user must read as the schema default (10/day, 0 used) -- got {status!r}"
    )


@pytest.mark.asyncio
async def test_concurrent_requests_at_the_last_slot_only_one_wins(_cleanup):
    pool, user_ids = _cleanup
    user_id = uuid4()
    user_ids.append(user_id)
    await _seed(pool, user_id, daily_limit=10, daily_used=9)

    results = await asyncio.gather(
        check_and_increment(pool, user_id),
        check_and_increment(pool, user_id),
    )

    granted = [r for r in results if r is not None]
    blocked = [r for r in results if r is None]
    assert len(granted) == 1 and len(blocked) == 1, (
        "PRD 8 Edge Cases: 'Multi-tab concurrent submit at the limit -- only "
        "the first transaction wins' -- with exactly one slot free, two "
        f"concurrent requests must split 1 granted / 1 blocked, got {results!r}"
    )
    row = await _row(pool, user_id)
    assert row["daily_used"] == 10, (
        "the counter must land at exactly the cap, not overshoot from a lost "
        f"update between the two concurrent transactions -- got {row['daily_used']!r}"
    )
