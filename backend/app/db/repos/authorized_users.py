from __future__ import annotations

import asyncpg


async def check_active(pool: asyncpg.Pool, email: str) -> bool:
    """Self-registering denylist check (PRD 1): creates the row on first sight
    and returns the current is_active in a single atomic round-trip."""
    async with pool.acquire() as conn:
        return await conn.fetchval(
            """
            INSERT INTO authorized_users (email) VALUES ($1)
            ON CONFLICT (email) DO UPDATE SET email = EXCLUDED.email
            RETURNING is_active
            """,
            email,
        )
