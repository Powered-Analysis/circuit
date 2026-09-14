from __future__ import annotations

from uuid import UUID

import asyncpg

from app.models.output import AssembledReport


async def list_user_reports(pool: asyncpg.Pool, user_id: UUID) -> list[asyncpg.Record]:
    async with pool.acquire() as conn:
        return await conn.fetch(
            """
            SELECT critique_log.request_id, submissions.submitted_at,
                   critique_log.verdict, critique_log.finding_count,
                   critique_log.highest_severity, submissions.share_slug
            FROM submissions
            JOIN critique_log ON critique_log.request_id = submissions.request_id
            WHERE submissions.user_id = $1
              AND critique_log.status IN ('complete', 'partial_failure')
            ORDER BY submissions.submitted_at DESC
            """,
            user_id,
        )


async def create_critique_log(pool: asyncpg.Pool, request_id: UUID) -> None:
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO critique_log (request_id, status)
            VALUES ($1, 'in_progress')
            ON CONFLICT (request_id) DO NOTHING
            """,
            request_id,
        )


async def log_rate_limited(pool: asyncpg.Pool, request_id: UUID) -> None:
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO critique_log (request_id, status)
            VALUES ($1, 'rate_limited')
            ON CONFLICT (request_id) DO UPDATE SET status = 'rate_limited'
            """,
            request_id,
        )


async def fail_critique_log(pool: asyncpg.Pool, request_id: UUID) -> None:
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO critique_log (request_id, status)
            VALUES ($1, 'failed')
            ON CONFLICT (request_id) DO UPDATE SET status = 'failed'
            """,
            request_id,
        )


async def finalize_critique_log(pool: asyncpg.Pool, report: AssembledReport, latency_ms_token: int, latency_ms_total: int) -> None:
    highest = report.highest_severity.value if report.highest_severity else None
    # PRD 9 critique_log.status: 'partial_failure' when the shipped report has
    # >=1 unavailable category, 'complete' otherwise — distinct from the
    # all-reviewers-failed 'failed' status written by fail_critique_log.
    status = "partial_failure" if report.unavailable_categories else "complete"
    async with pool.acquire() as conn:
        await conn.execute(
            """
            UPDATE critique_log SET
                status = $2,
                verdict = $3,
                finding_count = $4,
                highest_severity = $5,
                report_return_time = NOW(),
                latency_ms_token = $6,
                latency_ms_total = $7
            WHERE request_id = $1
            """,
            report.request_id,
            status,
            report.verdict.value,
            report.finding_count,
            highest,
            latency_ms_token,
            latency_ms_total,
        )
