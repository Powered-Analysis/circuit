"""The 90-day retention scrub — `scrub_expired_submissions` (PRD 9 §Data Retention).

Circuit's disclosure copy promises: "Circuit stores your data, the written
feedback Circuit generates about it..., and any follow-up chat messages for
up to 90 days, after which this data is permanently deleted." This module is
that promise's enforcement point. It permanently deletes/nulls the class-1
content past the 90-day window (the submitted analysis, the generated
critique, and chat message content), while preserving the class-3
non-identifying summary/metadata (`critique_log`, `user_feedback`, `prompts`
are exempt outright; chat_log keeps its row and turn/role/cache-token/
timestamp metadata, matching reviewer_log/context_log's null-and-preserve
pattern) and the class-2 report HTML in Storage, which lives until the user
deletes their data or account — a distinct, user-triggered path
(`app/data_deletion.py`) this scrub never touches. See
`app/db/repos/retention.py` for the exact per-table mapping.

Scheduling: v1 runs a single, perpetually-running Fly Machine (fly.toml:
`auto_stop_machines = off`, `min_machines_running = 1`), so `start()` below
wires a daily in-process loop the same way `app/fly_oidc.py` wires its token
refresher — no separate cron infrastructure needed for a one-Machine
deployment. `scripts/scrub_expired_submissions.py` is the operator CLI for an
ad hoc or backfill run outside that schedule.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import asyncpg

from app import storage
from app.db.repos.retention import list_expired_attachment_storage_keys, scrub_expired_content

logger = logging.getLogger(__name__)

DEFAULT_RETENTION_DAYS = 90
_SCRUB_INTERVAL_SECONDS = 24 * 60 * 60


@dataclass
class ScrubResult:
    submissions_in_scope: int
    attachments_scrubbed: int
    reviewer_rows_scrubbed: int
    chat_messages_scrubbed: int
    storage_failures: int


async def scrub_expired_submissions(
    pool: asyncpg.Pool,
    *,
    older_than_days: int = DEFAULT_RETENTION_DAYS,
    now: datetime | None = None,
) -> ScrubResult:
    """Permanently deletes/nulls generated content on submissions past the
    retention window.

    Calendar-based and idempotent (PRD 9): every field this touches is only
    ever set to NULL or deleted, so re-running against already-scrubbed rows
    is a no-op — safe for the daily loop to re-cover the same rows on every
    run rather than tracking a high-water mark.
    """
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=older_than_days)

    attachment_keys = await list_expired_attachment_storage_keys(pool, cutoff)
    storage_failures = 0
    for key in attachment_keys:
        if not await storage.delete_attachment(key):
            storage_failures += 1
            logger.warning(
                "scrub_expired_submissions: failed to delete attachment (key=%s)", key
            )

    submissions_in_scope, attachments_scrubbed, reviewer_rows_scrubbed, chat_messages_scrubbed = (
        await scrub_expired_content(pool, cutoff)
    )

    result = ScrubResult(
        submissions_in_scope=submissions_in_scope,
        attachments_scrubbed=attachments_scrubbed,
        reviewer_rows_scrubbed=reviewer_rows_scrubbed,
        chat_messages_scrubbed=chat_messages_scrubbed,
        storage_failures=storage_failures,
    )
    logger.info(
        "scrub_expired_submissions complete (cutoff=%s): submissions_in_scope=%d, "
        "attachments_scrubbed=%d, reviewer_rows_scrubbed=%d, chat_messages_scrubbed=%d, "
        "storage_failures=%d",
        cutoff.isoformat(),
        result.submissions_in_scope,
        result.attachments_scrubbed,
        result.reviewer_rows_scrubbed,
        result.chat_messages_scrubbed,
        result.storage_failures,
    )
    return result


async def _scrub_loop(pool: asyncpg.Pool, interval: int) -> None:
    while True:
        await asyncio.sleep(interval)
        try:
            await scrub_expired_submissions(pool)
        except Exception:
            logger.exception("scrub_expired_submissions failed; retrying next cycle")


def start(pool: asyncpg.Pool) -> asyncio.Task:
    """Starts the daily retention-scrub background loop.

    The first run fires one interval from now, not immediately, so a redeploy
    doesn't re-run the scrub on every restart — v1's rolling daily cadence
    doesn't need a precise first-run time (PRD 9: "calendar-based, rolling
    daily purge, not per-group").
    """
    return asyncio.create_task(_scrub_loop(pool, _SCRUB_INTERVAL_SECONDS))
