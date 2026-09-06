from __future__ import annotations

import json
from uuid import UUID

import asyncpg

from app.config import settings
from app.models.input import RawSubmissionInput


async def create_submission(
    pool: asyncpg.Pool,
    inp: RawSubmissionInput,
    validated: bool,
    app_version: str | None = None,
) -> None:
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO submissions
                (request_id, user_id, submitted_at, submission_validated,
                 model_version, capture_source, harness_run_id, app_version)
            VALUES ($1, $2, NOW(), $3, $4, $5, $6, $7)
            ON CONFLICT (request_id) DO NOTHING
            """,
            inp.request_id,
            inp.user_id,
            validated,
            settings.reviewer_model,
            inp.capture_source,
            inp.harness_run_id,
            app_version,
        )
        if inp.pasted_text:
            await conn.execute(
                "INSERT INTO submission_text (request_id, input_text) VALUES ($1, $2) ON CONFLICT DO NOTHING",
                inp.request_id,
                inp.pasted_text,
            )


async def get_submission_owner(pool: asyncpg.Pool, request_id: UUID) -> UUID | None:
    async with pool.acquire() as conn:
        return await conn.fetchval(
            "SELECT user_id FROM submissions WHERE request_id = $1",
            request_id,
        )


async def mark_gate1_rejected(
    pool: asyncpg.Pool,
    request_id: UUID,
    rejection_type: str,
    rejection_message: str,
) -> None:
    async with pool.acquire() as conn:
        await conn.execute(
            """
            UPDATE submissions
            SET submission_validated = FALSE,
                rejection_type = $2,
                rejection_message = $3
            WHERE request_id = $1
            """,
            request_id,
            rejection_type,
            rejection_message,
        )
