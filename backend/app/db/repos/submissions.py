from __future__ import annotations

import json
import secrets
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
            # model_version records the submission-level default reviewer model
            # (PRD 9). Sourced from the single config var so the logged value
            # tracks what actually ran instead of a hardcoded literal (#88).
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


async def get_or_create_share_slug(
    pool: asyncpg.Pool, request_id: UUID, user_id: UUID
) -> str | None:
    """Owner-gated mint of a report's public share slug (PRD 10 § Report Recovery).

    Returns the report's share slug, creating one on first request and reusing it
    on every later call so a report has one stable share link. Returns None when
    the caller does not own the report (or it doesn't exist) — the caller turns
    that into a 404, never a 403, so the endpoint can't confirm a request_id
    belongs to someone else (same privacy stance as the permalink route).

    The SELECT ... FOR UPDATE serializes concurrent first-share clicks so two
    slugs are never minted for one report.
    """
    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow(
                "SELECT user_id, share_slug FROM submissions WHERE request_id = $1 FOR UPDATE",
                request_id,
            )
            if row is None or row["user_id"] != user_id:
                return None
            if row["share_slug"]:
                return row["share_slug"]
            slug = secrets.token_urlsafe(24)
            await conn.execute(
                "UPDATE submissions SET share_slug = $2 WHERE request_id = $1",
                request_id,
                slug,
            )
            return slug


async def get_request_id_for_share_slug(pool: asyncpg.Pool, share_slug: str) -> UUID | None:
    """Resolves a public share slug back to its request_id (unauthenticated route)."""
    async with pool.acquire() as conn:
        return await conn.fetchval(
            "SELECT request_id FROM submissions WHERE share_slug = $1",
            share_slug,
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
