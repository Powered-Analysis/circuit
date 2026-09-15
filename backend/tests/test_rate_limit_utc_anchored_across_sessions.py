"""
`rate_limits`' UTC-anchoring under session-timezone skew (PRD 8 / issue #251)
-- falsifying tests written from spec and the issue, independent of the
implementation.

Governing spec: refs/circuit-prds/v1/prd8_rate_limiting_request_lifecycle.md

  - Reset Logic: "when a user's `last_reset` predates the current UTC date,
    their effective `daily_used` is treated as 0 and the row is reset
    atomically with that request's own increment." / "No user is ever
    over-blocked past midnight UTC."
  - Technical Considerations: "Clock skew at UTC midnight is the main
    correctness risk."

Issue #251 ("Staging: Phase 2 reviewer_log write fails with asyncpg 'prepared
statement does not exist'") found that the rate limiter's UTC-anchoring
previously relied on the pool's session-level `timezone` GUC pin (so
`CURRENT_DATE` would resolve on the UTC calendar) -- and that this pin is
*not* guaranteed under Supabase's transaction pooler, where consecutive
statements on one client connection can be served by different backends.
The fix anchors every rate-limit date comparison explicitly in SQL via
`(now() at time zone 'utc')::date`, so the result no longer depends on
whatever timezone GUC the acquiring session happens to have.

Public interface under test: `app.db.repos.rate_limits.check_and_increment(pool,
user_id) -> RateLimitStatus | None` and `get_status(pool, user_id) ->
RateLimitStatus`, called against a *deliberately timezone-skewed* asyncpg pool
(simulating a pooled session whose GUC pin didn't take) rather than the app's
own UTC-pinned pool -- exactly the gap issue #251 identified. The skew is
applied via asyncpg's `setup` hook (`SET TIME ZONE` re-run on every checkout)
rather than `server_settings`, because this repo's own `DATABASE_URL`
pooler silently ignores a `timezone` startup parameter -- itself a live,
reproducible instance of "a session-level GUC pin isn't guaranteed to apply
under Supabase's pooler," the exact class of failure issue #251 reports.

"True UTC now" is read from the database itself (`select now() at time zone
'utc'`), the same clock and the same expression the fix under test uses --
not Python's `datetime.now(timezone.utc)` -- so there's no window near a
midnight/noon turnover where the two clocks could disagree about which day
it is and trip the setup-assumption guard below on a false red.

A fixed session-timezone offset can only force the session's own CURRENT_DATE
to diverge from the true UTC calendar day in one direction at a time,
depending on the real wall-clock hour (legal UTC offsets run +14/-12, which
don't jointly span a full 24h day). The lag scenario is only reachable in the
morning UTC half of the day and the ahead/bypass scenario only in the
afternoon UTC half; there is no fixed offset that reproduces both at every
hour. Rather than picking one branch silently based on wall-clock hour, each
direction is its own test that explicitly skips (with the checked hour in the
reason) on the half of the day it can't reach -- so a regression that broke
only one direction shows up as a skip in that run's report, not silence.

Requires a live Postgres reachable via `DATABASE_URL`; skips (not fails) when
none is reachable, matching test_rate_limit_atomic_sql.py's convention (see
conftest.py's `pool_or_skip`).
"""
from __future__ import annotations

from datetime import timedelta
from uuid import uuid4

import asyncpg
import pytest

from app.config import settings
from app.db.repos.rate_limits import check_and_increment, get_status
from tests.conftest import pool_or_skip

pytestmark = pytest.mark.db


@pytest.fixture
async def _cleanup():
    user_ids: list = []
    pool = await pool_or_skip()
    yield pool, user_ids
    if user_ids:
        await pool.execute("DELETE FROM rate_limits WHERE user_id = ANY($1::uuid[])", user_ids)


async def _true_utc_now(pool: asyncpg.Pool):
    """The same clock and expression PR #262's fix anchors on, not Python's."""
    return await pool.fetchval("SELECT (now() at time zone 'utc')")


async def _skewed_pool(tz_name: str) -> asyncpg.Pool:
    async def _pin_session_timezone(conn: asyncpg.Connection) -> None:
        await conn.execute(f"SET TIME ZONE '{tz_name}'")

    return await asyncpg.create_pool(
        settings.database_url,
        min_size=1,
        max_size=1,
        statement_cache_size=0,
        setup=_pin_session_timezone,
    )


async def test_reset_boundary_is_utc_anchored_when_session_lags_true_utc(_cleanup):
    app_pool, user_ids = _cleanup
    user_id = uuid4()
    user_ids.append(user_id)

    utc_now = await _true_utc_now(app_pool)
    if utc_now.hour >= 12:
        pytest.skip(
            f"true UTC hour is {utc_now.hour}: Etc/GMT+12 (UTC-12) can't push the "
            "session's own CURRENT_DATE back a full calendar day from here -- this "
            "direction is only reachable when the true UTC hour is < 12"
        )
    # Etc/GMT+12 = UTC-12: a session this far behind still reads "today" as one
    # calendar day earlier than true UTC, for any true-UTC hour < 12.
    tz_name, session_date = "Etc/GMT+12", utc_now.date() - timedelta(days=1)

    skewed_pool = await _skewed_pool(tz_name)
    try:
        observed = await skewed_pool.fetchval("SELECT CURRENT_DATE")
        assert observed == session_date, (
            f"test setup assumption broken: expected the {tz_name} session's own "
            f"CURRENT_DATE to read {session_date} (true UTC date is {utc_now.date()}), "
            f"got {observed} -- the hour-based branch above no longer holds"
        )

        # Seed last_reset at the *session's* current date (yesterday, from true
        # UTC's perspective), already at cap. A session-timezone-dependent
        # implementation (bare CURRENT_DATE) would see last_reset == CURRENT_DATE
        # and refuse to reset, wrongly blocking a user whose true UTC day has
        # already turned over.
        await app_pool.execute(
            "INSERT INTO rate_limits (user_id, daily_limit, daily_used, last_reset) "
            "VALUES ($1, 10, 10, $2)",
            user_id, session_date,
        )
        status = await check_and_increment(skewed_pool, user_id)
        assert status is not None, (
            "PRD 8 Reset Logic: a stale row from a prior UTC day must reset even "
            f"when the acquiring session's own timezone GUC reads today as "
            f"{session_date} instead of the true UTC date {utc_now.date()} "
            "(issue #251 -- the session-pinned-UTC assumption doesn't hold under "
            "Supabase's transaction pooler)"
        )
        assert (status.used, status.remaining) == (1, 9), (
            f"reset and increment must land in the same atomic statement, got {status!r}"
        )
        live = await get_status(skewed_pool, user_id)
        assert (live.used, live.remaining) == (1, 9), (
            f"get_status must agree with the write it just observed, got {live!r}"
        )
    finally:
        await skewed_pool.close()


async def test_reset_boundary_is_utc_anchored_when_session_leads_true_utc(_cleanup):
    app_pool, user_ids = _cleanup
    user_id = uuid4()
    user_ids.append(user_id)

    utc_now = await _true_utc_now(app_pool)
    if utc_now.hour < 10:
        pytest.skip(
            f"true UTC hour is {utc_now.hour}: Etc/GMT-14 (UTC+14) can't push the "
            "session's own CURRENT_DATE forward a full calendar day from here -- this "
            "direction is only reachable when the true UTC hour is >= 10"
        )
    # Etc/GMT-14 = UTC+14: a session this far ahead already reads "today" as one
    # calendar day later than true UTC, for any true-UTC hour >= 10.
    tz_name, session_date = "Etc/GMT-14", utc_now.date() + timedelta(days=1)

    skewed_pool = await _skewed_pool(tz_name)
    try:
        observed = await skewed_pool.fetchval("SELECT CURRENT_DATE")
        assert observed == session_date, (
            f"test setup assumption broken: expected the {tz_name} session's own "
            f"CURRENT_DATE to read {session_date} (true UTC date is {utc_now.date()}), "
            f"got {observed} -- the hour-based branch above no longer holds"
        )

        # Seed last_reset at *true* UTC's current date, already at cap. A session
        # ahead of UTC (its own CURRENT_DATE reads tomorrow) must not grant a
        # spurious extra day's allowance early -- that would be a rate-limit
        # bypass, not just an over-block.
        await app_pool.execute(
            "INSERT INTO rate_limits (user_id, daily_limit, daily_used, last_reset) "
            "VALUES ($1, 10, 10, $2)",
            user_id, utc_now.date(),
        )
        status = await check_and_increment(skewed_pool, user_id)
        assert status is None, (
            "PRD 8 Reset Logic: a user still at cap on the true UTC calendar day "
            "must stay blocked even when the acquiring session's own timezone GUC "
            f"already reads tomorrow ({session_date}) -- got {status!r} "
            "(issue #251 -- would otherwise let a skewed pooled session grant an "
            "extra day's submissions early)"
        )
        live = await get_status(skewed_pool, user_id)
        assert (live.used, live.remaining) == (10, 0), (
            f"get_status must not report a fresh day's allowance either, got {live!r}"
        )
    finally:
        await skewed_pool.close()
