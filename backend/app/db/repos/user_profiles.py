"""Server-side consent recording (PRD 9 §user_profiles / PRD 10 §133-134).

PRD 9 defines `user_profiles.consent_granted`/`consent_timestamp` (defaulting
to `TRUE`/`NOW()` at row creation) as the record of "the user acknowledged the
disclosure." PRD 10's first-session modal spec (line 134) is explicit that
acknowledging it "writes `consent_granted = True` + `consent_timestamp`" —
until now nothing in the backend performed that write, so the columns only
ever held their creation-time defaults regardless of whether the modal was
ever shown or acknowledged. No code path inserts a `user_profiles` row today
(PRD 1's auth flow delegates entirely to Supabase Auth), so this upserts
rather than assuming a row already exists.
"""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

import asyncpg


async def record_consent(pool: asyncpg.Pool, user_id: UUID, *, granted: bool, when: datetime) -> None:
    """Records that `user_id` acknowledged the disclosure at `when`.

    `when` is caller-supplied (rather than `NOW()`) so the write reflects the
    moment the user actually acknowledged the modal, not the moment this
    query happens to execute.
    """
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO user_profiles (user_id, consent_granted, consent_timestamp)
            VALUES ($1, $2, $3)
            ON CONFLICT (user_id) DO UPDATE
                SET consent_granted = EXCLUDED.consent_granted,
                    consent_timestamp = EXCLUDED.consent_timestamp
            """,
            user_id,
            granted,
            when,
        )
