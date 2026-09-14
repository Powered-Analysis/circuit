"""Operator CLI for the 90-day retention scrub (PRD 9 §Data Retention).

The scrub runs automatically as a daily in-process loop in production
(`app/retention.py`'s `start()`, wired into `app/main.py`'s lifespan) — an
operator does not need to run this for the scrub to happen. This CLI exists
for an ad hoc or backfill run (e.g. a non-default window, or re-running after
downtime) outside that schedule.

Usage (from backend/):
    uv run python scripts/scrub_expired_submissions.py
    uv run python scripts/scrub_expired_submissions.py --older-than-days 90
"""
from __future__ import annotations

import asyncio
import sys

from app.db.connection import close_pool, get_pool
from app.retention import DEFAULT_RETENTION_DAYS, scrub_expired_submissions


async def _run(older_than_days: int) -> None:
    pool = await get_pool()
    try:
        result = await scrub_expired_submissions(pool, older_than_days=older_than_days)
        print(
            f"Scrubbed submissions older than {older_than_days} days: "
            f"{result.submissions_in_scope} submission(s) in scope, "
            f"{result.attachments_scrubbed} attachment(s) scrubbed, "
            f"{result.reviewer_rows_scrubbed} reviewer_log row(s) scrubbed, "
            f"{result.chat_messages_scrubbed} chat message(s) scrubbed, "
            f"{result.storage_failures} Storage failure(s)."
        )
    finally:
        await close_pool()


def _parse_args(argv: list[str]) -> int:
    older_than_days = DEFAULT_RETENTION_DAYS
    positional = []
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--older-than-days":
            if i + 1 >= len(argv):
                print("--older-than-days requires a value", file=sys.stderr)
                sys.exit(2)
            try:
                older_than_days = int(argv[i + 1])
            except ValueError:
                print(f"Invalid --older-than-days (must be an int): {argv[i + 1]!r}", file=sys.stderr)
                sys.exit(2)
            i += 2
            continue
        positional.append(arg)
        i += 1
    if positional:
        print(
            "Usage: uv run python scripts/scrub_expired_submissions.py [--older-than-days N]",
            file=sys.stderr,
        )
        sys.exit(2)
    return older_than_days


if __name__ == "__main__":
    asyncio.run(_run(_parse_args(sys.argv[1:])))
