from __future__ import annotations

from uuid import UUID

import asyncpg


async def upsert_finding_vote(
    pool: asyncpg.Pool,
    request_id: UUID,
    reviewer_category: str,
    finding_index: int,
    vote: str,
) -> None:
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO user_feedback (request_id, target_type, reviewer_category, finding_index, vote)
            VALUES ($1, 'finding', $2, $3, $4)
            ON CONFLICT (request_id, reviewer_category, finding_index) WHERE target_type = 'finding'
            DO UPDATE SET vote = EXCLUDED.vote, updated_at = NOW()
            """,
            request_id,
            reviewer_category,
            finding_index,
            vote,
        )


async def upsert_chat_vote(
    pool: asyncpg.Pool,
    request_id: UUID,
    chat_log_id: UUID,
    vote: str,
) -> None:
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO user_feedback (request_id, target_type, chat_log_id, vote)
            VALUES ($1, 'chat_message', $2, $3)
            ON CONFLICT (chat_log_id) WHERE target_type = 'chat_message'
            DO UPDATE SET vote = EXCLUDED.vote, updated_at = NOW()
            """,
            request_id,
            chat_log_id,
            vote,
        )


async def delete_finding_vote(
    pool: asyncpg.Pool,
    request_id: UUID,
    reviewer_category: str,
    finding_index: int,
) -> None:
    # Clearing a vote removes the row entirely — an un-voted finding is the
    # absence of a row, so no "none" value is ever stored (vote_enum stays
    # up/down, no schema change). Idempotent: deleting a nonexistent vote is a
    # no-op, so an untoggle succeeds whether or not a vote was there.
    async with pool.acquire() as conn:
        await conn.execute(
            """
            DELETE FROM user_feedback
            WHERE target_type = 'finding'
              AND request_id = $1
              AND reviewer_category = $2
              AND finding_index = $3
            """,
            request_id,
            reviewer_category,
            finding_index,
        )


async def delete_chat_vote(
    pool: asyncpg.Pool,
    chat_log_id: UUID,
) -> None:
    # See delete_finding_vote: clearing removes the row, idempotently.
    async with pool.acquire() as conn:
        await conn.execute(
            """
            DELETE FROM user_feedback
            WHERE target_type = 'chat_message'
              AND chat_log_id = $1
            """,
            chat_log_id,
        )
