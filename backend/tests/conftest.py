"""Shared fixtures for tests/. Currently just the live-Postgres helper used by
the handful of tests that exercise a real `asyncpg.Pool` against `DATABASE_URL`
(the `circuit-ci` Supabase project, issue #70) instead of mocking at the repo-
function boundary -- needed wherever the behavior under test lives in
Postgres's own SQL evaluation (a `CASE`, an `ON CONFLICT`, a `WHERE`-gated
`UPDATE`), not in any Python branch that mocking `asyncpg` could stand in for.
Fail-loud contract: when `DATABASE_URL` is set (the circuit-ci-backed
`backend-tests.yml` gate, issue #70) an unreachable database FAILS the test
— the point of wiring the gate to a real Postgres is that a `db`-marked test
cannot go green by silently skipping. With no `DATABASE_URL` (local dev, no
DB) these tests skip so the mocked suite still runs. First established in
test_reviewer_log_error_detail_upsert.py (PR #154); centralized here once a
second file needed the same convention.
"""
from __future__ import annotations

import asyncio
import os

import pytest

from app.db.connection import close_pool, get_pool


@pytest.fixture(autouse=True)
async def _reset_pool_per_test():
    # `get_pool()` caches a module-global `asyncpg.Pool` bound to whichever
    # event loop created it. pytest-asyncio hands each test function its own
    # loop, so a pool left open from one test is unusable (and hangs/errors)
    # in the next. Closing after every test is a no-op for tests that never
    # touch a real pool (close_pool() only acts if one was created).
    yield
    await close_pool()


async def pool_or_skip():
    try:
        return await asyncio.wait_for(get_pool(), timeout=5)
    except Exception as exc:  # noqa: BLE001
        # DATABASE_URL in the environment is the "a database is deliberately
        # configured" signal: CI sets it from a secret (issue #70). We can't key off
        # settings.database_url — it always defaults to a localhost URL, so it can't
        # tell "configured" from "unset". Configured-but-unreachable is a failure;
        # unconfigured is a skip.
        if os.environ.get("DATABASE_URL"):
            pytest.fail(
                f"DATABASE_URL is set but Postgres was unreachable "
                f"({type(exc).__name__}: {exc}). A configured database must be "
                f"reachable — the gate fails here instead of skipping (issue #70)."
            )
        pytest.skip(f"no DATABASE_URL configured and no reachable Postgres ({type(exc).__name__}: {exc})")
