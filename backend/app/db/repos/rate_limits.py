from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from uuid import UUID

import asyncpg
from pydantic import BaseModel, Field


class RateLimitStatus(BaseModel):
    limit: int
    used: int
    remaining: int
    resets_at: datetime
    # Internal carrier for the UTC day this reservation was booked on, so
    # release_increment can scope a refund to the exact day-epoch it's undoing
    # (issue #266) and never credit a later epoch across a UTC-midnight rollover.
    # Populated only by check_and_increment; excluded from serialization so the
    # public /api/rate-limit remaining-count contract (PRD 8/PRD 10) is unchanged
    # (resets_at already conveys the reset boundary to clients).
    last_reset: date | None = Field(default=None, exclude=True)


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
            RETURNING daily_used, daily_limit, last_reset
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
        last_reset=row["last_reset"],
    )


async def release_increment(pool: asyncpg.Pool, user_id: UUID, reserved_day: date) -> RateLimitStatus | None:
    """Compensating release of a reserved daily-cap slot (issue #266 / PRD 8).

    Used when a submission that already passed check_and_increment fails
    server-side before ever delivering a report — the reservation shouldn't
    cost the user a critique for a bad server window. Like check_and_increment,
    this is a single statement, so it's race-safe: the row-level UPDATE can't
    interleave with a concurrent increment or release on the same row.

    `reserved_day` is the UTC day (RateLimitStatus.last_reset) captured at the
    moment the reservation was made — the WHERE clause matches that *captured
    epoch* rather than recomputing "today" at refund time. This matters across
    a UTC-midnight rollover: if the row's last_reset has since advanced (a
    natural lazy reset, or an intervening same-user reservation that landed on
    the new day) the stale refund correctly no-ops instead of decrementing a
    newer epoch's live counter — recomputing "now" here would otherwise let a
    late-arriving refund for a stale day-D reservation erase a day-(D+1)
    reservation's legitimate charge. The daily_used > 0 guard still stops the
    decrement from underflowing below zero.

    Returns the post-release RateLimitStatus, or None when there was nothing
    to refund (the row has moved past reserved_day, or daily_used is already 0).
    """
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            UPDATE rate_limits
            SET daily_used = daily_used - 1
            WHERE user_id = $1
              AND last_reset = $2
              AND daily_used > 0
            RETURNING daily_used, daily_limit
            """,
            user_id,
            reserved_day,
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
