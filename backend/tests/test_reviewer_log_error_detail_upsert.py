"""
`reviewer_log` upsert error_detail semantics (PRD 4 Structured Output
Contract; `technical_architecture_spec.md`'s `reviewer_log` field table) --
falsifying test written from spec, independent of the implementation.

Originally written against `technical_architecture_spec.md`'s "Null on
success" field note for `reviewer_log.error_detail`, asserting that a clean
successful re-run of a previously-failed (request_id, category) clears the
column. That assertion failed against `main` and was raised as a
spec-vs-code discrepancy on PR #154 / issue #39 item 3.

Nicky arbitrated on PR #154 (2026-09-10): the `ON CONFLICT ... DO UPDATE`
CASE (`app/db/repos/reviewer_log.py`, `schema.sql`) is intentional, not a
bug -- "we never overwrite data that we might later like to analyze,
ESPECIALLY error logging." A prior failure's `error_detail` is preserved
(never nulled out) by a later clean success on the same row; it's cleared
only when a later run has its own non-null `error_detail` that gets
concatenated in, or trivially when the row had no prior detail at all. Per
that ruling this test now asserts the preserve-on-success behavior instead
of the clear-on-success behavior the spec's "Null on success" line implied.
The spec doc itself is out of date -- see the conformance issue filed
against `technical_architecture_spec.md` referenced in the PR.

Closing issue #39, item 3 (scoped into the cycle's acceptance criteria by
Nicky's 2026-08-27 grooming comment -- "upsert refreshing error_detail" is
one of the three bullets this cycle is held to). "Refreshes" is now
understood, per Nicky's arbitration, to mean "the column is kept
up to date without ever silently erasing a prior failure's reason" -- not
"cleared to NULL the moment a run succeeds."

Public interface under test:
`app.db.repos.reviewer_log.write_reviewer_log(pool, result: ReviewerResult,
request_id: UUID) -> None`, and its `ON CONFLICT (request_id, category)`
upsert in `app/db/schema.sql` (`reviewer_log` PK is `(request_id,
category)`).

This exercises a second, independent `write_reviewer_log` call for the same
(request_id, category) -- a genuine re-run of the row. It is *not* testing
the dispatcher's own single-call in-process retry (PRD 4: "the initial
failure reason ... is recorded ... with the retry", which the dispatcher
composes into `result.error_detail` itself, once, before the one
`write_reviewer_log` call per submission -- see
`app/dispatcher/dispatcher.py::_run_reviewer_with_timeout` and
`test_dispatcher_retry_timeout.py`, which already cover that path).

Requires a live Postgres reachable via `DATABASE_URL` -- the `circuit-ci`
Supabase project wired into the SDET/engineer CI loops specifically so
DB-writing code paths don't have to be deferred to human review (issue #70,
`docs/team/ops.md` "Secrets map", `85aa3b2`). This is the one repo function
that can't be faithfully exercised through the `messages.create`-boundary
mocking convention used elsewhere in this suite: the behavior lives in
Postgres's own `CASE` evaluation inside the upsert, not in any Python
branch, so mocking `asyncpg` would only prove which SQL string got sent,
never what it actually does. Skips (not fails) when no such Postgres is
reachable -- e.g. the DB-free `backend-tests.yml` PR gate.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app.db.connection import close_pool, get_pool
from app.db.repos.reviewer_log import write_reviewer_log
from app.models.output import ReviewerCategory, ReviewerResult, ReviewerStatus


@pytest.fixture(autouse=True)
async def _reset_pool_per_test():
    # `get_pool()` caches a module-global `asyncpg.Pool` bound to whichever
    # event loop created it. pytest-asyncio hands each test function its own
    # loop, so a pool left open from one test is unusable (and hangs/errors)
    # in the next. This file is the only place in the suite that exercises a
    # real pool rather than mocking `get_pool`, so close it after every test
    # here to keep the two DB tests independent.
    yield
    await close_pool()


async def _pool_or_skip():
    try:
        return await asyncio.wait_for(get_pool(), timeout=5)
    except Exception as exc:  # noqa: BLE001 -- any connection failure means "skip", not "error"
        pytest.skip(f"no reachable Postgres via DATABASE_URL ({type(exc).__name__}: {exc})")


def _result(status: ReviewerStatus, error_detail: str | None) -> ReviewerResult:
    now = datetime.now(timezone.utc)
    return ReviewerResult(
        category=ReviewerCategory.measurement,
        status=status,
        error_detail=error_detail,
        started_at=now,
        completed_at=now,
        latency_ms=100,
        reviewer_backend="test-model",
        prompt_hash="testhash0001",
    )


@pytest.mark.asyncio
async def test_upsert_preserves_error_detail_on_a_clean_successful_rerun():
    pool = await _pool_or_skip()
    request_id = uuid4()
    async with pool.acquire() as conn:
        await conn.execute("INSERT INTO submissions (request_id) VALUES ($1)", request_id)

    try:
        # First run for this (request_id, category) failed after exhausting
        # its retry, and got logged with a diagnostic reason.
        await write_reviewer_log(
            pool, _result(ReviewerStatus.api_error, "boom: first run failed"), request_id
        )

        # A later, independent re-run of the same (request_id, category) --
        # e.g. a resubmission of the same request -- succeeds cleanly this
        # time, with error_detail=None per the ReviewerResult contract on
        # success.
        await write_reviewer_log(pool, _result(ReviewerStatus.success, None), request_id)

        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT status, error_detail FROM reviewer_log WHERE request_id = $1 AND category = $2",
                request_id, ReviewerCategory.measurement.value,
            )

        assert row["status"] == "success", (
            "status must still reflect the latest run even though error_detail "
            f"is preserved -- got {row['status']!r}"
        )
        assert row["error_detail"] == "boom: first run failed", (
            "Per Nicky's 2026-09-10 arbitration on PR #154, the ON CONFLICT ... "
            "DO UPDATE's error_detail CASE deliberately never erases a prior "
            "failure's diagnostic detail -- a later clean success (incoming "
            "error_detail IS NULL) falls through to "
            "`WHEN EXCLUDED.error_detail IS NULL THEN reviewer_log.error_detail`, "
            "keeping the old value so the row's failure history isn't silently "
            f"lost. Got {row['error_detail']!r} instead of the preserved prior "
            "detail -- the CASE expression's precedence changed."
        )
    finally:
        async with pool.acquire() as conn:
            await conn.execute("DELETE FROM submissions WHERE request_id = $1", request_id)


@pytest.mark.asyncio
async def test_upsert_concatenates_error_detail_across_two_failed_runs():
    pool = await _pool_or_skip()
    request_id = uuid4()
    async with pool.acquire() as conn:
        await conn.execute("INSERT INTO submissions (request_id) VALUES ($1)", request_id)

    try:
        await write_reviewer_log(
            pool, _result(ReviewerStatus.api_error, "boom: first run failed"), request_id
        )
        await write_reviewer_log(
            pool, _result(ReviewerStatus.timeout, "boom: second run timed out"), request_id
        )

        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT status, error_detail FROM reviewer_log WHERE request_id = $1 AND category = $2",
                request_id, ReviewerCategory.measurement.value,
            )

        assert row["status"] == "timeout"
        assert row["error_detail"] == "boom: first run failed\n---\nboom: second run timed out", (
            "Two independent failed runs on the same (request_id, category) "
            "should have their diagnostic details concatenated (the CASE's "
            "ELSE branch), not the later one clobbering the earlier -- got "
            f"{row['error_detail']!r}."
        )
    finally:
        async with pool.acquire() as conn:
            await conn.execute("DELETE FROM submissions WHERE request_id = $1", request_id)
