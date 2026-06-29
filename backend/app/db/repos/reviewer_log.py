from __future__ import annotations

import json
from uuid import UUID

import asyncpg

from app.models.output import ReviewerResult


async def write_reviewer_log(pool: asyncpg.Pool, result: ReviewerResult, request_id: UUID) -> None:
    findings_json = None
    if result.findings is not None:
        findings_json = json.dumps([f.model_dump() for f in result.findings])

    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO reviewer_log (
                request_id, category, status, findings, reasoning_summary,
                error_detail, started_at, completed_at, latency_ms,
                reviewer_backend, tokens_in, tokens_out
            ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12)
            ON CONFLICT (request_id, category) DO UPDATE SET
                status = EXCLUDED.status,
                findings = EXCLUDED.findings,
                reasoning_summary = EXCLUDED.reasoning_summary
            """,
            request_id,
            result.category.value,
            result.status.value,
            findings_json,
            result.reasoning_summary,
            result.error_detail,
            result.started_at,
            result.completed_at,
            result.latency_ms,
            result.reviewer_backend,
            result.tokens_in,
            result.tokens_out,
        )
