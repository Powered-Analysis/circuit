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


async def get_chat_message_owner(pool: asyncpg.Pool, chat_log_id: UUID) -> asyncpg.Record | None:
    """Resolves a chat turn's owning submission + user via its own FK, so chat
    feedback ownership is derived from `chat_log_id` itself rather than trusted
    from a client-supplied request_id (which could name a different submission
    the caller happens to own). Returns None if no such turn exists.
    """
    async with pool.acquire() as conn:
        return await conn.fetchrow(
            """
            SELECT chat_log.request_id, submissions.user_id
            FROM chat_log
            JOIN submissions ON submissions.request_id = chat_log.request_id
            WHERE chat_log.id = $1
            """,
            chat_log_id,
        )
