"""Operator CLI for the delete_user_data path (PRD 9 Q9-1/Q9-2).

Self-service deletion via the authenticated `DELETE /api/account/data`
endpoint (`app/api/account.py`) is the primary path for a user's "delete my
data" action (PRD 10 settings). This CLI serves as the operator/support
fallback — e.g. a support-initiated deletion on a user's behalf, or bulk
operator cleanup — for cases that don't go through the API.

Usage (from backend/):
    uv run python scripts/delete_user_data.py <user_id>
    uv run python scripts/delete_user_data.py --dry-run <user_id>

The deletion is irreversible and unscoped for the given user, so --dry-run
reports what *would* be removed (submission + Storage-object counts) without
deleting anything — an operator can confirm the user_id maps to the expected
data before running the real thing.
"""
from __future__ import annotations

import asyncio
import sys
from uuid import UUID

from app.data_deletion import delete_user_data
from app.db.connection import close_pool, get_pool
from app.db.repos.data_deletion import list_deletion_targets


async def _run(user_id: UUID, dry_run: bool) -> None:
    pool = await get_pool()
    try:
        if dry_run:
            attachment_keys, request_ids = await list_deletion_targets(pool, user_id)
            print(
                f"[dry-run] Would delete data for user {user_id}: "
                f"{len(request_ids)} submission(s) (plus all cascaded child rows), "
                f"{len(attachment_keys)} attachment object(s) and their report HTML "
                f"from Storage. Re-run without --dry-run to delete."
            )
            return
        result = await delete_user_data(pool, user_id)
        print(
            f"Deleted data for user {user_id}: "
            f"{result.submissions_deleted} submission(s), "
            f"{result.attachments_deleted} attachment(s), "
            f"{result.reports_deleted} report(s) removed from Storage, "
            f"{result.storage_failures} Storage failure(s)."
        )
    finally:
        await close_pool()


def _parse_args(argv: list[str]) -> tuple[UUID, bool]:
    dry_run = "--dry-run" in argv
    positional = [a for a in argv if a != "--dry-run"]
    if len(positional) != 1:
        print(
            "Usage: uv run python scripts/delete_user_data.py [--dry-run] <user_id>",
            file=sys.stderr,
        )
        sys.exit(2)
    try:
        return UUID(positional[0]), dry_run
    except ValueError:
        print(f"Invalid user_id (must be a UUID): {positional[0]!r}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    target_user_id, is_dry_run = _parse_args(sys.argv[1:])
    asyncio.run(_run(target_user_id, is_dry_run))
