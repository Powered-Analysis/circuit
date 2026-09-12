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
                request_id, category, status, findings, reasoning_summary, thinking_summary,
                error_detail, started_at, completed_at, latency_ms,
                reviewer_backend, tokens_in, tokens_out, prompt_hash
            ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14)
            ON CONFLICT (request_id, category) DO UPDATE SET
                status = EXCLUDED.status,
                findings = EXCLUDED.findings,
                reasoning_summary = EXCLUDED.reasoning_summary,
                thinking_summary = EXCLUDED.thinking_summary,
                error_detail = CASE
                    WHEN reviewer_log.error_detail IS NULL THEN EXCLUDED.error_detail
                    WHEN EXCLUDED.error_detail IS NULL THEN reviewer_log.error_detail
                    ELSE reviewer_log.error_detail || E'\\n---\\n' || EXCLUDED.error_detail
                END,
                prompt_hash = EXCLUDED.prompt_hash
            """,
            request_id,
            result.category.value,
            result.status.value,
            findings_json,
            result.reasoning_summary,
            result.thinking_summary,
            result.error_detail,
            result.started_at,
            result.completed_at,
            result.latency_ms,
            result.reviewer_backend,
            result.tokens_in,
            result.tokens_out,
            result.prompt_hash,
        )


async def read_reviewer_thinking(
    pool: asyncpg.Pool, request_id: UUID, category: str
) -> str | None:
    """Fetch one reviewer's thinking summary for a session (PRD 4b — the chat
    agent's get_reviewer_thinking tool reads only this column, scoped to the
    request_id and a single reviewer category)."""
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT thinking_summary FROM reviewer_log WHERE request_id = $1 AND category = $2",
            request_id,
            category,
        )
    return row["thinking_summary"] if row else None
