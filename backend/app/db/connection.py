"""asyncpg connection pool. Swap DATABASE_URL env var to point at Supabase in Phase 3."""
from __future__ import annotations

import asyncpg

from app.config import settings

_pool: asyncpg.Pool | None = None


async def get_pool() -> asyncpg.Pool:
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(
            settings.database_url,
            min_size=2,
            max_size=10,
            command_timeout=30,
            # Pin every session to UTC so CURRENT_DATE / date casts resolve on the
            # UTC calendar regardless of the cluster's default timezone. The rate
            # limiter (PRD 8) resets on a 00:00 UTC boundary keyed off a plain
            # DATE column, and local dev Postgres isn't guaranteed to be UTC.
            server_settings={"timezone": "UTC"},
        )
    return _pool


async def close_pool() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None
