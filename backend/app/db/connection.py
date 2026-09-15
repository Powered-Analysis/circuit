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
            # Under Supabase's transaction pooler a client connection's consecutive
            # transactions can land on different backends, so asyncpg's per-connection
            # cache of named prepared statements goes stale (the second backend never
            # saw the Parse). Disabling it costs one extra Parse per query — negligible
            # at Circuit's volume — and makes the pool safe under either pooler mode.
            statement_cache_size=0,
            # Pin every session to UTC as defense-in-depth for session/direct
            # connections. Under the transaction pooler this session GUC isn't
            # guaranteed to apply, so the rate limiter (PRD 8) also anchors its
            # UTC-calendar date resolution explicitly in SQL via
            # (now() at time zone 'utc')::date (see rate_limits.py) rather than
            # relying on this pin alone.
            server_settings={"timezone": "UTC"},
        )
    return _pool


async def close_pool() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None
