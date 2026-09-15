"""
`rate_limits.release_increment`'s compensating-release SQL (issue #266) --
falsifying tests written from the issue, independent of the implementation.

Governing issue: #266's Ask requires the refund to work "without reintroducing
a race on the atomic increment (see test_rate_limit_atomic_sql.py /
check_and_increment's current atomicity)" -- i.e. the release must be a single
atomic statement, must never underflow `daily_used` below zero, and must not
be fooled by a UTC-midnight rollover into crediting a day it didn't reserve.

None of this lives in a PRD (PRD 8 describes the up-front charge only, not a
refund concept) -- it is pinned directly against the SQL's own contract:
`release_increment(pool, user_id, reserved_day) -> RateLimitStatus | None`,
which only ever decrements a live counter for the exact day it reserved.

Follows test_rate_limit_atomic_sql.py's real-Postgres convention verbatim
(`pool_or_skip`, `pytest.mark.db`) -- this behavior lives in Postgres's own
`UPDATE ... WHERE` evaluation, not in any Python branch a mock could stand in
for.

Requires a live Postgres reachable via `DATABASE_URL`. Skips (not fails) when
no such Postgres is reachable.
"""
from __future__ import annotations

import asyncio
from datetime import date, timedelta
from uuid import uuid4

import pytest

from app.db.repos.rate_limits import release_increment
from tests.conftest import pool_or_skip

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
async def test_release_increment_decrements_the_reserved_day_row(_cleanup):
    pool, user_ids = _cleanup
    user_id = uuid4()
    user_ids.append(user_id)
    today = date.today()
    await _seed(pool, user_id, daily_limit=10, daily_used=4, last_reset=today)

    status = await release_increment(pool, user_id, today)

    assert status is not None
    assert (status.limit, status.used, status.remaining) == (10, 3, 7), (
        f"a refund for the currently-reserved day must decrement daily_used by "
        f"exactly one -- got {status!r}"
    )
    row = await _row(pool, user_id)
    assert row["daily_used"] == 3, "the decrement must actually persist, not just the return value"


@pytest.mark.asyncio
async def test_release_increment_noops_when_the_row_has_since_rolled_to_a_new_day(_cleanup):
    """Issue #266: a refund must match the *reserved* day, not 'today' at
    refund time -- a late refund for a stale day-D reservation must not erase
    a day-(D+1) reservation's legitimate charge."""
    pool, user_ids = _cleanup
    user_id = uuid4()
    user_ids.append(user_id)
    today = date.today()
    yesterday = today - timedelta(days=1)
    # Row is already on a fresh day's charge (daily_used=1, last_reset=today);
    # a stale reservation from yesterday tries to refund into it.
    await _seed(pool, user_id, daily_limit=10, daily_used=1, last_reset=today)

    status = await release_increment(pool, user_id, yesterday)

    assert status is None, (
        f"a refund scoped to a day the row has since moved past must no-op, not "
        f"decrement the newer day's charge -- got {status!r}"
    )
    row = await _row(pool, user_id)
    assert row["daily_used"] == 1, "the newer day's legitimate charge must be untouched"


@pytest.mark.asyncio
async def test_release_increment_never_underflows_below_zero(_cleanup):
    pool, user_ids = _cleanup
    user_id = uuid4()
    user_ids.append(user_id)
    today = date.today()
    await _seed(pool, user_id, daily_limit=10, daily_used=0, last_reset=today)

    status = await release_increment(pool, user_id, today)

    assert status is None, f"a row already at daily_used=0 must not be decremented below zero -- got {status!r}"
    row = await _row(pool, user_id)
    assert row["daily_used"] == 0


@pytest.mark.asyncio
async def test_concurrent_releases_do_not_double_refund_a_single_reservation(_cleanup):
    """Mirrors test_rate_limit_atomic_sql.py's concurrent check_and_increment
    coverage: exactly one of two concurrent releases against a single
    available slot must succeed, and the counter must land exactly at zero,
    never negative."""
    pool, user_ids = _cleanup
    user_id = uuid4()
    user_ids.append(user_id)
    today = date.today()
    await _seed(pool, user_id, daily_limit=10, daily_used=1, last_reset=today)

    results = await asyncio.gather(
        release_increment(pool, user_id, today),
        release_increment(pool, user_id, today),
    )

    granted = [r for r in results if r is not None]
    noop = [r for r in results if r is None]
    assert len(granted) == 1 and len(noop) == 1, (
        f"with exactly one refundable slot, two concurrent releases must split "
        f"1 applied / 1 no-op, got {results!r}"
    )
    row = await _row(pool, user_id)
    assert row["daily_used"] == 0, f"the counter must land at exactly zero, never negative -- got {row['daily_used']!r}"
