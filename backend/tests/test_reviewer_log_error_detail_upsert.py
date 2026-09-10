"""
`reviewer_log` upsert error_detail semantics (PRD 4 Structured Output
Contract; `technical_architecture_spec.md`'s `reviewer_log` field table) —
falsifying test written from spec, independent of the implementation.

Governing spec: refs/circuit-prds/v1/technical_architecture_spec.md,
`reviewer_log` field table:
  "error_detail | text | Diagnostic info on error. Null on success."

Closing issue #39, item 3 (scoped into the cycle's acceptance criteria by
Nicky's 2026-08-27 grooming comment -- "upsert refreshing error_detail" is
one of the three bullets this cycle is held to):
  "`reviewer_log` upsert drops `error_detail`. The `ON CONFLICT ... DO
  UPDATE` (`reviewer_log.py:24-28`) refreshes status/findings/
  reasoning_summary/prompt_hash but not `error_detail` -- a re-run keeps a
  stale retry reason next to fresh results."

Public interface under test:
`app.db.repos.reviewer_log.write_reviewer_log(pool, result: ReviewerResult,
request_id: UUID) -> None`, and its `ON CONFLICT (request_id, category)`
upsert in `app/db/schema.sql` (`reviewer_log` PK is `(request_id,
category)`).

This exercises a second, independent `write_reviewer_log` call for the same
(request_id, category) -- a genuine re-run of the row, which is exactly the
scenario issue #39 names ("a re-run keeps a stale retry reason"). It is
*not* testing the dispatcher's own single-call in-process retry (PRD 4:
"the initial failure reason ... is recorded ... with the retry", which the
dispatcher composes into `result.error_detail` itself, once, before the one
`write_reviewer_log` call per submission -- see
`app/dispatcher/dispatcher.py::_run_reviewer_with_timeout` and
`test_dispatcher_retry_timeout.py`, which already cover that path).

Requires a live Postgres reachable via `DATABASE_URL` -- the `circuit-ci`
Supabase project wired into the SDET/engineer CI loops specifically so
DB-writing code paths don't have to be deferred to human review (issue #70,
`docs/team/ops.md` "Secrets map", `85aa3b2`). This is the one repo function
that can't be faithfully exercised through the `messages.create`-boundary
mocking convention used elsewhere in this suite: the bug lives in
Postgres's own `CASE` evaluation inside the upsert, not in any Python
branch, so mocking `asyncpg` would only prove which SQL string got sent,
never what it actually does. Skips (not fails) when no such Postgres is
reachable -- e.g. the DB-free `backend-tests.yml` PR gate -- the assertion
itself is never weakened, only gated on infra availability.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app.db.connection import get_pool
from app.db.repos.reviewer_log import write_reviewer_log
from app.models.output import ReviewerCategory, ReviewerResult, ReviewerStatus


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
async def test_upsert_clears_error_detail_on_a_clean_successful_rerun():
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

        assert row["status"] == "success"
        assert row["error_detail"] is None, (
            "technical_architecture_spec.md's reviewer_log.error_detail field is "
            "documented 'Null on success', and issue #39 item 3's acceptance "
            "criterion is that the upsert refreshes error_detail rather than "
            f"leaving a stale reason next to fresh results -- got a leftover "
            f"error_detail of {row['error_detail']!r} on a row whose current "
            "status is 'success'. The ON CONFLICT ... DO UPDATE's error_detail "
            "CASE expression only takes EXCLUDED.error_detail when the existing "
            "row's error_detail is NULL or the incoming one is non-NULL; when an "
            "old failure's error_detail is followed by a clean success (incoming "
            "error_detail IS NULL), it falls through to "
            "`WHEN EXCLUDED.error_detail IS NULL THEN reviewer_log.error_detail` "
            "and keeps the old value instead of clearing it."
        )
    finally:
        async with pool.acquire() as conn:
            await conn.execute("DELETE FROM submissions WHERE request_id = $1", request_id)
