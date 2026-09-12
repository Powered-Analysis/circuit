"""Shared fixtures for tests/. Currently just the live-Postgres helper used by
the handful of tests that exercise a real `asyncpg.Pool` against `DATABASE_URL`
(the `circuit-ci` Supabase project, issue #70) instead of mocking at the repo-
function boundary -- needed wherever the behavior under test lives in
Postgres's own SQL evaluation (a `CASE`, an `ON CONFLICT`, a `WHERE`-gated
`UPDATE`), not in any Python branch that mocking `asyncpg` could stand in for.
Skips (not fails) when no such Postgres is reachable, e.g. the DB-free
`backend-tests.yml` PR gate. First established in test_reviewer_log_error_detail_upsert.py
(PR #154); centralized here once a second file needed the same convention.
"""
from __future__ import annotations

import asyncio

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
    except Exception as exc:  # noqa: BLE001 -- any connection failure means "skip", not "error"
        pytest.skip(f"no reachable Postgres via DATABASE_URL ({type(exc).__name__}: {exc})")
