from __future__ import annotations

from uuid import UUID

import asyncpg

from app.models.output import AssembledReport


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


async def finalize_critique_log(pool: asyncpg.Pool, report: AssembledReport, latency_ms_token: int, latency_ms_total: int) -> None:
    highest = report.highest_severity.value if report.highest_severity else None
    async with pool.acquire() as conn:
        await conn.execute(
            """
            UPDATE critique_log SET
                status = 'complete',
                verdict = $2,
                finding_count = $3,
                highest_severity = $4,
                report_return_time = NOW(),
                latency_ms_token = $5,
                latency_ms_total = $6
            WHERE request_id = $1
            """,
            report.request_id,
            report.verdict.value,
            report.finding_count,
            highest,
            latency_ms_token,
            latency_ms_total,
        )
