from __future__ import annotations

import json

import asyncpg

from app.models.output import ContextReviewerResult


async def write_context_log(pool: asyncpg.Pool, result: ContextReviewerResult, request_id) -> None:
    extracted = None
    if result.extracted_context:
        extracted = json.dumps(result.extracted_context.model_dump())

    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO context_log (
                request_id, context_approved, rejection_type, rejection_message,
                analysis_domain, analysis_type, extracted_context, reasoning_summary,
                status, error_detail, started_at, completed_at, latency_ms,
                reviewer_backend, tokens_in, tokens_out, prompt_hash
            ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17)
            ON CONFLICT (request_id) DO UPDATE SET
                context_approved = EXCLUDED.context_approved,
                status = EXCLUDED.status,
                prompt_hash = EXCLUDED.prompt_hash
            """,
            request_id,
            result.context_approved,
            result.rejection_type.value if result.rejection_type else None,
            result.rejection_message,
            result.analysis_domain,
            result.analysis_type,
            extracted,
            result.reasoning_summary,
            result.status.value,
            result.error_detail,
            result.started_at,
            result.completed_at,
            result.latency_ms,
            result.reviewer_backend,
            result.tokens_in,
            result.tokens_out,
            result.prompt_hash,
        )
