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

Requires a live Postgres reachable via `DATABASE_URL`; skips (not fails) when
none is reachable, matching test_rate_limit_atomic_sql.py's convention (see
conftest.py's `pool_or_skip`).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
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


@pytest.mark.asyncio
async def test_reset_boundary_is_utc_anchored_independent_of_session_timezone(_cleanup):
    app_pool, user_ids = _cleanup
    user_id = uuid4()
    user_ids.append(user_id)

    utc_now = datetime.now(timezone.utc)
    # A fixed timezone offset can only force a session's own CURRENT_DATE to
    # diverge from the true UTC calendar day in one direction at a time,
    # depending on the real wall-clock hour (offset bounds are +14/-12h, so
    # neither direction is reachable at every hour of the day). Pick whichever
    # divergence is reachable right now rather than hardcoding one -- either
    # way it reproduces the same class of bug issue #251 found.
    if utc_now.hour < 12:
        # Etc/GMT+12 = UTC-12: a session this far behind still reads "today"
        # as one calendar day earlier than true UTC, for any true-UTC hour < 12.
        tz_name, session_date, scenario = "Etc/GMT+12", utc_now.date() - timedelta(days=1), "lag"
    else:
        # Etc/GMT-14 = UTC+14: a session this far ahead already reads "today"
        # as one calendar day later than true UTC, for any true-UTC hour >= 10.
        tz_name, session_date, scenario = "Etc/GMT-14", utc_now.date() + timedelta(days=1), "ahead"

    async def _pin_session_timezone(conn: asyncpg.Connection) -> None:
        await conn.execute(f"SET TIME ZONE '{tz_name}'")

    skewed_pool = await asyncpg.create_pool(
        settings.database_url,
        min_size=1,
        max_size=1,
        statement_cache_size=0,
        setup=_pin_session_timezone,
    )
    try:
        observed = await skewed_pool.fetchval("SELECT CURRENT_DATE")
        assert observed == session_date, (
            f"test setup assumption broken: expected the {tz_name} session's own "
            f"CURRENT_DATE to read {session_date} (true UTC date is {utc_now.date()}), "
            f"got {observed} -- the hour-based branch above no longer holds"
        )

        if scenario == "lag":
            # Seed last_reset at the *session's* current date (yesterday, from
            # true UTC's perspective), already at cap. A session-timezone-
            # dependent implementation (bare CURRENT_DATE) would see
            # last_reset == CURRENT_DATE and refuse to reset, wrongly blocking
            # a user whose true UTC day has already turned over.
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
        else:
            # Seed last_reset at *true* UTC's current date, already at cap. A
            # session ahead of UTC (its own CURRENT_DATE reads tomorrow) must
            # not grant a spurious extra day's allowance early -- that would be
            # a rate-limit bypass, not just an over-block.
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
