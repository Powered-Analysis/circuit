from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
from uuid import UUID

import asyncpg
from pydantic import BaseModel


class RateLimitStatus(BaseModel):
    limit: int
    used: int
    remaining: int
    resets_at: datetime


def _next_utc_midnight() -> datetime:
    now = datetime.now(timezone.utc)
    return datetime.combine(now.date() + timedelta(days=1), time.min, tzinfo=timezone.utc)


async def check_and_increment(pool: asyncpg.Pool, user_id: UUID) -> RateLimitStatus | None:
    """Atomic check-and-increment with a lazy daily reset (PRD 8).

    The WHERE clause compares this request's *effective used* — 0 when the row
    is stale from a prior UTC day, otherwise the stored daily_used — against
    daily_limit, so the update only fires while the user is genuinely under
    cap. Anchoring on effective-used (rather than letting a stale `last_reset`
    alone qualify the row) is what lets an operator override to daily_limit = 0
    block immediately even on a not-yet-reset row, and keeps this gate in step
    with get_status's effective-used reporting. Because this is a single
    statement, concurrent submissions can't both read a stale count and both
    pass — Postgres serializes the row-level UPDATE. This also guards the
    "submission at the boundary of UTC midnight" edge case: whichever request
    reaches the row first performs the reset atomically with its own increment.
    The date is anchored to the UTC calendar explicitly in SQL via
    (now() at time zone 'utc')::date, so it resolves correctly regardless of
    session timezone or pooler mode. The pool's session UTC pin (PRD 8, see
    app/db/connection.py) is retained as defense-in-depth.
    """
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO rate_limits (user_id, daily_used, last_reset)
            VALUES ($1, 1, (now() at time zone 'utc')::date)
            ON CONFLICT (user_id) DO UPDATE
            SET daily_used = CASE
                    WHEN rate_limits.last_reset < (now() at time zone 'utc')::date THEN 1
                    ELSE rate_limits.daily_used + 1
                END,
                last_reset = (now() at time zone 'utc')::date
            WHERE (CASE WHEN rate_limits.last_reset < (now() at time zone 'utc')::date
                        THEN 0 ELSE rate_limits.daily_used END)
                  < rate_limits.daily_limit
            RETURNING daily_used, daily_limit
            """,
            user_id,
        )

    if row is None:
        return None

    return RateLimitStatus(
        limit=row["daily_limit"],
        used=row["daily_used"],
        remaining=max(0, row["daily_limit"] - row["daily_used"]),
        resets_at=_next_utc_midnight(),
    )


async def get_status(pool: asyncpg.Pool, user_id: UUID) -> RateLimitStatus:
    """Read-only status for the remaining-count endpoint — never increments.

    Self-registers the row on first sight (mirroring authorized_users.check_active)
    so daily_limit — including any operator override — is read live from the DB,
    and computes the effective `used` in SQL (matching check_and_increment's gate)
    so a not-yet-persisted daily reset is reflected without writing one.
    The date is anchored to the UTC calendar explicitly in SQL via
    (now() at time zone 'utc')::date, so it resolves correctly regardless of
    session timezone or pooler mode; the pool's session UTC pin is retained as
    defense-in-depth.
    """
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO rate_limits (user_id) VALUES ($1)
            ON CONFLICT (user_id) DO UPDATE SET user_id = EXCLUDED.user_id
            RETURNING daily_limit,
                      CASE WHEN last_reset < (now() at time zone 'utc')::date THEN 0 ELSE daily_used END AS used
            """,
            user_id,
        )

    return RateLimitStatus(
        limit=row["daily_limit"],
        used=row["used"],
        remaining=max(0, row["daily_limit"] - row["used"]),
        resets_at=_next_utc_midnight(),
    )
