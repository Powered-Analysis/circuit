"""Queries backing the 90-day retention scrub, `scrub_expired_submissions`
(PRD 9 §Data Retention).

Per-table action mirrors `reviewer_log`/`context_log`'s null-and-preserve
pattern: null class-1 content, keep class-3 execution metadata intact.
`chat_log` follows that same pattern here (Nicky, PR #230 review — supersedes
PRD 9's original "delete chat_log rows outright" mapping; see the follow-up
issue tracking the PRD 9 text update). `critique_log`, `user_feedback`, and
`prompts` are untouched (indefinitely-retained class-3 summary data), and the
report HTML in Storage is untouched too (removed only by full data/account
deletion — see app/data_deletion.py, a distinct, user-triggered path this
scrub never runs). Everything here keys off `submissions.submitted_at <
cutoff`, so a submission crosses into scope the day it turns
`older_than_days` old, and the scrub is safe to re-run daily — nulling an
already-null column is a no-op, not an error.
"""
from __future__ import annotations

from datetime import datetime

import asyncpg


def _affected(status: str) -> int:
    return int(status.split()[-1])


async def list_expired_attachment_storage_keys(pool: asyncpg.Pool, cutoff: datetime) -> list[str]:
    """Reads the Storage keys the scrub must delete before nulling `storage_url`.

    Must run before scrub_expired_content: once storage_url is nulled, the
    key to delete from Storage no longer exists anywhere.
    """
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT submission_attachments.storage_url
            FROM submission_attachments
            JOIN submissions ON submissions.request_id = submission_attachments.request_id
            WHERE submissions.submitted_at < $1
              AND submission_attachments.storage_url IS NOT NULL
            """,
            cutoff,
        )
    return [row["storage_url"] for row in rows]


async def scrub_expired_content(pool: asyncpg.Pool, cutoff: datetime) -> tuple[int, int, int, int]:
    """Nulls class-1 generated content past the retention window, including
    chat turn content — the row and its class-3 metadata (turn_index, role,
    cache token counts, created_at, prompt_hash) are preserved.

    Returns (submissions_in_scope, attachments_scrubbed, reviewer_rows_scrubbed,
    chat_messages_scrubbed).
    """
    async with pool.acquire() as conn:
        async with conn.transaction():
            submissions_in_scope = await conn.fetchval(
                "SELECT COUNT(*) FROM submissions WHERE submitted_at < $1",
                cutoff,
            )

            await conn.execute(
                """
                UPDATE submissions
                SET rejection_message = NULL
                WHERE submitted_at < $1 AND rejection_message IS NOT NULL
                """,
                cutoff,
            )

            await conn.execute(
                """
                UPDATE submission_text
                SET input_text = NULL
                FROM submissions
                WHERE submission_text.request_id = submissions.request_id
                  AND submissions.submitted_at < $1
                  AND submission_text.input_text IS NOT NULL
                """,
                cutoff,
            )

            attachments_status = await conn.execute(
                """
                UPDATE submission_attachments
                SET storage_url = NULL, original_filename = NULL
                FROM submissions
                WHERE submission_attachments.request_id = submissions.request_id
                  AND submissions.submitted_at < $1
                  AND (submission_attachments.storage_url IS NOT NULL
                       OR submission_attachments.original_filename IS NOT NULL)
                """,
                cutoff,
            )

            await conn.execute(
                """
                UPDATE context_log
                SET extracted_context = NULL, reasoning_summary = NULL, thinking_summary = NULL
                FROM submissions
                WHERE context_log.request_id = submissions.request_id
                  AND submissions.submitted_at < $1
                  AND (context_log.extracted_context IS NOT NULL
                       OR context_log.reasoning_summary IS NOT NULL
                       OR context_log.thinking_summary IS NOT NULL)
                """,
                cutoff,
            )

            reviewer_status = await conn.execute(
                """
                UPDATE reviewer_log
                SET findings = NULL, reasoning_summary = NULL, thinking_summary = NULL
                FROM submissions
                WHERE reviewer_log.request_id = submissions.request_id
                  AND submissions.submitted_at < $1
                  AND (reviewer_log.findings IS NOT NULL
                       OR reviewer_log.reasoning_summary IS NOT NULL
                       OR reviewer_log.thinking_summary IS NOT NULL)
                """,
                cutoff,
            )

            chat_status = await conn.execute(
                """
                UPDATE chat_log
                SET content = NULL
                FROM submissions
                WHERE chat_log.request_id = submissions.request_id
                  AND submissions.submitted_at < $1
                  AND chat_log.content IS NOT NULL
                """,
                cutoff,
            )

    return (
        int(submissions_in_scope),
        _affected(attachments_status),
        _affected(reviewer_status),
        _affected(chat_status),
    )
