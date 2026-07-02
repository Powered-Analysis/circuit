from __future__ import annotations

from uuid import UUID, uuid4

import asyncpg


async def write_chat_turn(
    pool: asyncpg.Pool,
    request_id: UUID,
    turn_index: int,
    role: str,
    content: str,
    chat_log_id: UUID | None = None,
    cache_read_tokens: int | None = None,
    cache_write_tokens: int | None = None,
    prompt_hash: str | None = None,
) -> UUID:
    row_id = chat_log_id or uuid4()
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO chat_log (
                id, request_id, turn_index, role, content,
                cache_read_tokens, cache_write_tokens, prompt_hash
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
            """,
            row_id, request_id, turn_index, role, content,
            cache_read_tokens, cache_write_tokens, prompt_hash,
        )
    return row_id
