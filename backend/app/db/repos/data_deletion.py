"""Queries backing the server-side delete_user_data(user_id) function (PRD 9 Q9-1/Q9-2)."""
from __future__ import annotations

from uuid import UUID

import asyncpg


async def list_deletion_targets(pool: asyncpg.Pool, user_id: UUID) -> tuple[list[str], list[UUID]]:
    """Reads the Storage keys a delete_user_data run must scrub.

    Must run before delete_user_submissions: the attachment storage_urls and
    report request_ids only exist in the DB rows that DELETE FROM submissions
    (and its ON DELETE CASCADE children) is about to remove.
    """
    async with pool.acquire() as conn:
        request_ids = [
            row["request_id"]
            for row in await conn.fetch(
                "SELECT request_id FROM submissions WHERE user_id = $1",
                user_id,
            )
        ]
        attachment_keys = [
            row["storage_url"]
            for row in await conn.fetch(
                """
                SELECT storage_url
                FROM submission_attachments
                WHERE request_id = ANY($1::uuid[]) AND storage_url IS NOT NULL
                """,
                request_ids,
            )
        ]
    return attachment_keys, request_ids


async def delete_user_submissions(pool: asyncpg.Pool, user_id: UUID) -> int:
    """Deletes a user's submissions, cascading to all linked child rows.

    Relies on the ON DELETE CASCADE foreign keys already defined in
    schema.sql for submission_text, submission_attachments, context_log,
    critique_log, reviewer_log, chat_log, and user_feedback (PRD 9 Q9-1).
    """
    async with pool.acquire() as conn:
        status = await conn.execute("DELETE FROM submissions WHERE user_id = $1", user_id)
    return int(status.split()[-1])
